from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Generator, Literal

import jwt
import psycopg
from argon2 import PasswordHasher
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres@localhost/cancer_sein_test")
JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGORITHM = "HS256"
JWT_MINUTES = int(os.getenv("JWT_MINUTES", "30"))
TOTP_ENCRYPTION_KEY = os.getenv("TOTP_ENCRYPTION_KEY")
PII_ENCRYPTION_KEY = os.getenv("PII_ENCRYPTION_KEY")
PHONE_HASH_HMAC_KEY = os.getenv("PHONE_HASH_HMAC_KEY")
TOTP_CHALLENGE_MINUTES = 5
TOTP_MAX_ATTEMPTS = 5
SMS_CHALLENGE_MINUTES = 5
SMS_MAX_ATTEMPTS = 5
SMS_MODE = os.getenv("SMS_MODE", "disabled")
DEMO_MODE = os.getenv("DEMO_MODE", "false").strip().lower() == "true"

app = FastAPI(title="Application cancer du sein API", version="0.1.0")
security = HTTPBearer(auto_error=False)
LOGIN_FAILURES: dict[str, list[float]] = {}
password_hasher = PasswordHasher()


@contextmanager
def db() -> Generator[psycopg.Connection, None, None]:
    with psycopg.connect(DATABASE_URL) as conn:
        yield conn


def make_token(subject: str, kind: str, role: str | None = None, challenge_id: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "kind": kind,
        "iat": now,
        "exp": now + timedelta(minutes=JWT_MINUTES),
    }
    if role:
        payload["role"] = role
    if challenge_id:
        payload["jti"] = challenge_id
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _fernet() -> Fernet:
    if not TOTP_ENCRYPTION_KEY:
        raise RuntimeError("TOTP_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(TOTP_ENCRYPTION_KEY.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise RuntimeError("TOTP_ENCRYPTION_KEY is invalid") from exc


def _pii_fernet() -> Fernet:
    if not PII_ENCRYPTION_KEY:
        raise RuntimeError("PII_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(PII_ENCRYPTION_KEY.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise RuntimeError("PII_ENCRYPTION_KEY is invalid") from exc


def encrypt_phone_number(phone_number: str) -> bytes:
    return _pii_fernet().encrypt(phone_number.encode("utf-8"))


def decrypt_phone_number(encrypted_phone_number: bytes) -> str:
    try:
        return _pii_fernet().decrypt(bytes(encrypted_phone_number)).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Phone identity is not available") from exc


def normalize_phone_number(phone_number: str) -> str:
    normalized = phone_number.strip().replace(" ", "").replace("-", "")
    if not normalized.startswith("+") or not normalized[1:].isdigit() or len(normalized) < 8:
        raise HTTPException(status_code=422, detail="Invalid phone number")
    return normalized


def hash_phone_number(phone_number: str) -> str:
    if not PHONE_HASH_HMAC_KEY or len(PHONE_HASH_HMAC_KEY.encode("utf-8")) < 32:
        raise RuntimeError("PHONE_HASH_HMAC_KEY must be configured with at least 32 bytes")
    return hmac.new(PHONE_HASH_HMAC_KEY.encode("utf-8"), phone_number.encode("utf-8"), hashlib.sha256).hexdigest()


def upgrade_legacy_phone_hash(conn: psycopg.Connection, phone_number: str) -> str:
    current_hash = hash_phone_number(phone_number)
    legacy_hash = hashlib.sha256(phone_number.encode("utf-8")).hexdigest()
    matches = conn.execute(
        "SELECT user_pid,phone_hash FROM identities WHERE phone_hash IN (%s,%s) FOR UPDATE",
        (current_hash, legacy_hash),
    ).fetchall()
    if len(matches) > 1:
        raise HTTPException(status_code=409, detail="Phone identity conflict requires reconciliation")
    if matches and matches[0][1].strip() == legacy_hash:
        conn.execute("UPDATE identities SET phone_hash=%s WHERE user_pid=%s", (current_hash, matches[0][0]))
    return current_hash


def encrypt_totp_secret(secret: str) -> bytes:
    return _fernet().encrypt(secret.encode("ascii"))


def _decrypt_totp_secret(encrypted_secret: bytes) -> str:
    try:
        return _fernet().decrypt(bytes(encrypted_secret)).decode("ascii")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="MFA is not available") from exc


def totp_code(secret: str, timestamp: int | None = None) -> str:
    now = int(time.time()) if timestamp is None else int(timestamp)
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8), casefold=True)
    counter = struct.pack(">Q", now // 30)
    digest = hmac.new(key, counter, "sha1").digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def matching_totp_counter(secret: str, code: str, timestamp: int | None = None) -> int | None:
    now = int(time.time()) if timestamp is None else int(timestamp)
    current_counter = now // 30
    for counter in (current_counter - 1, current_counter, current_counter + 1):
        if counter >= 0 and hmac.compare_digest(totp_code(secret, counter * 30), code):
            return counter
    return None


def valid_totp(secret: str, code: str) -> bool:
    return matching_totp_counter(secret, code) is not None


def decode_token(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if payload.get("sub") is None or payload.get("kind") not in {"user", "staff", "staff_preauth"}:
        raise HTTPException(status_code=401, detail="Invalid token claims")
    return payload


def current_staff(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> dict:
    payload = decode_token(credentials)
    if payload.get("kind") != "staff":
        raise HTTPException(status_code=403, detail="Staff token required")
    with db() as conn:
        row = conn.execute("SELECT staff_id, role, active FROM staff WHERE staff_id = %s", (payload["sub"],)).fetchone()
    if not row or not row[2]:
        raise HTTPException(status_code=403, detail="Inactive staff account")
    return {"staff_id": row[0], "role": row[1]}


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> dict:
    payload = decode_token(credentials)
    if payload.get("kind") != "user":
        raise HTTPException(status_code=403, detail="User token required")
    return {"user_pid": payload["sub"]}


class StaffLogin(BaseModel):
    login: str
    password: str = Field(min_length=1)


class RegistrationRequest(BaseModel):
    phone_number: str
    age_band: str = Field(pattern=r"^(18–29|30–39|40–49|50–59|60\+)$")
    governorate: str = Field(pattern=r"^TN-[0-9]{2}$")
    preferred_language: str = Field(pattern=r"^(Darija|French|MSA|Mixed)$")
    age_confirmed_18plus: bool
    service_consent_given: bool
    service_consent_version: str = Field(pattern=r"^v[0-9]+\.[0-9]+$")


class RegistrationVerify(BaseModel):
    challenge_id: str
    code: str = Field(pattern=r"^[0-9]{6}$")


class SmsLoginRequest(BaseModel):
    phone_number: str


class TotpVerify(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ConsentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_purpose: Literal["Service use", "Health data", "Research interview", "Survey", "Usability test", "Recording"]
    consent_version: str = Field(pattern=r"^v[0-9]+\.[0-9]+$")
    status: str = Field(pattern="^(Given|Refused)$")
    capture_method: str = Field(default="In-app", pattern="^(In-app|Written form|Recorded verbal)$")


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age_band: str | None = Field(default=None, pattern=r"^(18–29|30–39|40–49|50–59|60\+)$")
    governorate: str | None = Field(default=None, pattern=r"^TN-(11|12|13|14|21|22|23|31|32|33|34|41|42|43|51|52|53|61|71|72|73|81|82|83)$")
    preferred_language: str | None = Field(default=None, pattern=r"^(Darija|French|MSA|Mixed)$")


class CarePhase(str, Enum):
    PROVISIONAL = "PROVISOIRE"
    DIAGNOSIS = "Diagnosis (PROVISOIRE)"
    ACTIVE_TREATMENT = "Active treatment (PROVISOIRE)"
    POST_TREATMENT = "Post-treatment (PROVISOIRE)"
    FOLLOW_UP = "Follow-up (PROVISOIRE)"
    REMISSION = "Remission (PROVISOIRE)"
    RECURRENCE = "Recurrence (PROVISOIRE)"
    PALLIATIVE_CARE = "Palliative care (PROVISOIRE)"


class SideEffect(str, Enum):
    PROVISIONAL = "PROVISOIRE"
    FATIGUE = "Fatigue (PROVISOIRE)"
    PAIN = "Pain (PROVISOIRE)"
    NAUSEA = "Nausea (PROVISOIRE)"
    VOMITING = "Vomiting (PROVISOIRE)"
    APPETITE_LOSS = "Appetite loss (PROVISOIRE)"
    INSOMNIA = "Insomnia (PROVISOIRE)"
    HOT_FLASHES = "Hot flashes (PROVISOIRE)"
    HAIR_LOSS = "Hair loss (PROVISOIRE)"
    LYMPHEDEMA = "Lymphedema (PROVISOIRE)"
    NEUROPATHY = "Neuropathy (PROVISOIRE)"
    MOOD_CHANGES = "Mood changes (PROVISOIRE)"


class HealthProfileUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cancer_type: Literal["Breast", "Cervical", "Other", "Prefer not to say"]
    care_phase: CarePhase = CarePhase.PROVISIONAL
    diagnosis_period_band: Literal["<1 yr", "1–2 yrs", "3–5 yrs", ">5 yrs", "Prefer not to say"]
    diagnosis_year: int | None = Field(default=None, ge=1950)
    treatment_types: list[Literal["Surgery", "Reconstruction", "Chemotherapy", "Radiotherapy", "Hormone therapy", "Targeted therapy", "Immunotherapy", "Prefer not to say"]] = Field(default_factory=list)
    facility_type: Literal["Public hospital", "Private clinic", "Abroad", "Prefer not to say"]
    fertility_info_interest: bool | None = None


class HealthCheckinCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkin_date: date
    side_effects: list[SideEffect] = Field(default_factory=list, max_length=20)


class DeletionClose(BaseModel):
    outcome: str | None = None


@app.on_event("startup")
def validate_security_configuration() -> None:
    if not JWT_SECRET or len(JWT_SECRET.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET must be configured with at least 32 bytes")
    _fernet()
    _pii_fernet()
    if not PHONE_HASH_HMAC_KEY or len(PHONE_HASH_HMAC_KEY.encode("utf-8")) < 32:
        raise RuntimeError("PHONE_HASH_HMAC_KEY must be configured with at least 32 bytes")


@app.get("/health")
def health() -> dict:
    with db() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/api/v1/profile")
def get_profile(user: dict = Depends(current_user)) -> dict:
    with db() as conn:
        row = conn.execute(
            "SELECT user_pid, age_band, governorate, preferred_language FROM users WHERE user_pid=%s",
            (user["user_pid"],),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return dict(zip(("user_pid", "age_band", "governorate", "preferred_language"), row))


@app.patch("/api/v1/profile")
def update_profile(body: ProfileUpdate, user: dict = Depends(current_user)) -> dict:
    changes = body.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise HTTPException(status_code=422, detail="At least one non-null profile field is required")
    assignments = ", ".join(f"{field}=%s" for field in changes)
    values = [*changes.values(), user["user_pid"]]
    with db() as conn:
        row = conn.execute(
            f"UPDATE users SET {assignments} WHERE user_pid=%s RETURNING user_pid,age_band,governorate,preferred_language",
            values,
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return dict(zip(("user_pid", "age_band", "governorate", "preferred_language"), row))


@app.post("/api/v1/registration/request-code")
def request_registration_code(body: RegistrationRequest) -> dict:
    if SMS_MODE != "simulated":
        raise HTTPException(status_code=503, detail="SMS delivery is not configured")
    if not body.age_confirmed_18plus:
        raise HTTPException(status_code=422, detail="Age confirmation required")
    if not body.service_consent_given:
        raise HTTPException(status_code=422, detail="Service consent is required")
    phone_number = normalize_phone_number(body.phone_number)
    code = f"{secrets.randbelow(1_000_000):06d}"
    with db() as conn:
        phone_hash = upgrade_legacy_phone_hash(conn, phone_number)
        challenge = conn.execute(
            "INSERT INTO otp_challenges (phone_hash, code_hash, mode, expires_at) "
            "VALUES (%s,%s,%s,now() + (%s * interval '1 minute')) RETURNING challenge_id, expires_at",
            (phone_hash, hashlib.sha256(code.encode("ascii")).hexdigest(), SMS_MODE, SMS_CHALLENGE_MINUTES),
        ).fetchone()
        conn.execute(
            "INSERT INTO registration_challenges (challenge_id, phone_number_encrypted, age_band, governorate, preferred_language,service_consent_version) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (challenge[0], encrypt_phone_number(phone_number), body.age_band, body.governorate, body.preferred_language, body.service_consent_version),
        )
    response = {"challenge_id": str(challenge[0]), "expires_at": challenge[1]}
    if SMS_MODE == "simulated":
        response["simulated_code"] = code
    return response


@app.post("/api/v1/registration/verify-code", status_code=201)
def verify_registration_code(body: RegistrationVerify) -> dict:
    with db() as conn:
        challenge = conn.execute(
            "SELECT o.challenge_id, o.phone_hash, o.code_hash, o.expires_at, o.attempts, o.consumed_at, "
            "r.phone_number_encrypted, r.age_band, r.governorate, r.preferred_language, r.service_consent_version "
            "FROM otp_challenges o JOIN registration_challenges r ON r.challenge_id = o.challenge_id "
            "WHERE o.challenge_id = %s::uuid FOR UPDATE",
            (body.challenge_id,),
        ).fetchone()
        if not challenge or challenge[5] is not None or challenge[3] <= datetime.now(timezone.utc) or challenge[10] is None:
            raise HTTPException(status_code=401, detail="Invalid or expired SMS challenge")
        if challenge[4] >= SMS_MAX_ATTEMPTS:
            raise HTTPException(status_code=429, detail="Too many invalid SMS attempts")
        code_hash = hashlib.sha256(body.code.encode("ascii")).hexdigest()
        if not hmac.compare_digest(code_hash, challenge[2]):
            attempts = challenge[4] + 1
            conn.execute("UPDATE otp_challenges SET attempts=%s WHERE challenge_id=%s", (attempts, body.challenge_id))
            conn.commit()
            if attempts >= SMS_MAX_ATTEMPTS:
                raise HTTPException(status_code=429, detail="Too many invalid SMS attempts")
            raise HTTPException(status_code=401, detail="Invalid SMS code")
        phone_number = normalize_phone_number(decrypt_phone_number(challenge[6]))
        phone_hash = upgrade_legacy_phone_hash(conn, phone_number)
        if challenge[1].strip() != phone_hash:
            conn.execute("UPDATE otp_challenges SET phone_hash=%s WHERE challenge_id=%s", (phone_hash, body.challenge_id))
        if conn.execute("SELECT 1 FROM identities WHERE phone_hash=%s", (phone_hash,)).fetchone():
            raise HTTPException(status_code=409, detail="Phone number already registered")
        user = conn.execute(
            "INSERT INTO users (age_band,governorate,preferred_language,age_confirmed_18plus) "
            "VALUES (%s,%s,%s,TRUE) RETURNING user_pid",
            (challenge[7], challenge[8], challenge[9]),
        ).fetchone()
        conn.execute(
            "INSERT INTO identities (user_pid,phone_number_encrypted,phone_hash) VALUES (%s,%s,%s)",
            (user[0], challenge[6], phone_hash),
        )
        consent_id = conn.execute(
            "SELECT 'CS-' || lpad((coalesce(max(substring(consent_id from 4)::int),0)+1)::text,5,'0') FROM consents"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method) "
            "VALUES (%s,%s,'Service use',%s,'Given',now(),'In-app')",
            (consent_id, user[0], challenge[10]),
        )
        conn.execute("UPDATE otp_challenges SET consumed_at=now() WHERE challenge_id=%s", (body.challenge_id,))
    return {"user_pid": str(user[0]), "access_token": make_token(str(user[0]), "user"), "token_type": "bearer"}


@app.post("/api/v1/sms-login/request-code")
def request_sms_login_code(body: SmsLoginRequest) -> dict:
    if SMS_MODE != "simulated":
        raise HTTPException(status_code=503, detail="SMS delivery is not configured")
    phone_number = normalize_phone_number(body.phone_number)
    code = f"{secrets.randbelow(1_000_000):06d}"
    with db() as conn:
        phone_hash = upgrade_legacy_phone_hash(conn, phone_number)
        challenge = conn.execute(
            "INSERT INTO otp_challenges (phone_hash,code_hash,mode,expires_at) "
            "VALUES (%s,%s,'simulated',now() + (%s * interval '1 minute')) "
            "RETURNING challenge_id,expires_at",
            (phone_hash, hashlib.sha256(code.encode("ascii")).hexdigest(), SMS_CHALLENGE_MINUTES),
        ).fetchone()
    return {"challenge_id": str(challenge[0]), "expires_at": challenge[1], "simulated_code": code}


@app.post("/api/v1/sms-login/verify-code")
def verify_sms_login_code(body: RegistrationVerify) -> dict:
    user_pid = None
    with db() as conn:
        challenge = conn.execute(
            "SELECT challenge_id,phone_hash,code_hash,expires_at,attempts,consumed_at,mode "
            "FROM otp_challenges WHERE challenge_id=%s::uuid FOR UPDATE",
            (body.challenge_id,),
        ).fetchone()
        if not challenge or challenge[5] is not None or challenge[3] <= datetime.now(timezone.utc):
            raise HTTPException(status_code=401, detail="Invalid or expired SMS challenge")
        if challenge[6] != "simulated":
            raise HTTPException(status_code=401, detail="Invalid SMS challenge")
        if challenge[4] >= SMS_MAX_ATTEMPTS:
            raise HTTPException(status_code=429, detail="Too many invalid SMS attempts")
        code_hash = hashlib.sha256(body.code.encode("ascii")).hexdigest()
        if not hmac.compare_digest(code_hash, challenge[2]):
            attempts = challenge[4] + 1
            conn.execute("UPDATE otp_challenges SET attempts=%s WHERE challenge_id=%s", (attempts, body.challenge_id))
            conn.commit()
            if attempts >= SMS_MAX_ATTEMPTS:
                raise HTTPException(status_code=429, detail="Too many invalid SMS attempts")
            raise HTTPException(status_code=401, detail="Invalid SMS code")
        account = conn.execute(
            "SELECT user_pid,phone_number_encrypted FROM identities WHERE phone_hash=%s FOR UPDATE",
            (challenge[1],),
        ).fetchone()
        if account:
            phone_number = normalize_phone_number(decrypt_phone_number(account[1]))
            phone_hash = upgrade_legacy_phone_hash(conn, phone_number)
            if challenge[1].strip() != phone_hash:
                conn.execute("UPDATE otp_challenges SET phone_hash=%s WHERE challenge_id=%s", (phone_hash, body.challenge_id))
        conn.execute("UPDATE otp_challenges SET consumed_at=now() WHERE challenge_id=%s", (body.challenge_id,))
        if account:
            user_pid = str(account[0])
    if not user_pid:
        raise HTTPException(status_code=401, detail="Invalid SMS credentials")
    return {"user_pid": user_pid, "access_token": make_token(user_pid, "user"), "token_type": "bearer"}


@app.post("/api/v1/staff-auth/login")
def staff_login(body: StaffLogin) -> dict:
    # Five wrong passwords block this login for 15 minutes (kept in memory).
    failures = [t for t in LOGIN_FAILURES.get(body.login, []) if time.monotonic() - t < 900]
    if len(failures) >= 5:
        raise HTTPException(status_code=429, detail="Too many attempts, try again later")
    with db() as conn:
        row = conn.execute(
            "SELECT staff_id, password_hash, role, active, mfa_enabled FROM staff WHERE login = %s",
            (body.login,),
        ).fetchone()
    if not row or not row[3]:
        LOGIN_FAILURES[body.login] = failures + [time.monotonic()]
        raise HTTPException(status_code=401, detail="Invalid credentials")
    try:
        password_hasher.verify(row[1], body.password)
    except Exception:
        LOGIN_FAILURES[body.login] = failures + [time.monotonic()]
        raise HTTPException(status_code=401, detail="Invalid credentials")
    LOGIN_FAILURES.pop(body.login, None)
    if row[4]:
        challenge_id = secrets.token_urlsafe(32)
        with db() as conn:
            conn.execute(
                "INSERT INTO totp_challenges (challenge_id, staff_id, expires_at) VALUES (%s,%s,now() + (%s * interval '1 minute'))",
                (challenge_id, row[0], TOTP_CHALLENGE_MINUTES),
            )
        preauth = make_token(row[0], "staff_preauth", row[2], challenge_id)
        return {"mfa_required": True, "preauth_token": preauth}
    return {"access_token": make_token(row[0], "staff", row[2]), "token_type": "bearer"}


@app.post("/api/v1/staff-auth/totp/verify")
def staff_totp_verify(body: TotpVerify, credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> dict:
    payload = decode_token(credentials)
    if payload.get("kind") != "staff_preauth":
        raise HTTPException(status_code=401, detail="Pre-authentication token required")
    challenge_id = payload.get("jti")
    if not challenge_id:
        raise HTTPException(status_code=401, detail="Invalid pre-authentication token")
    with db() as conn:
        challenge = conn.execute(
            "SELECT c.staff_id, c.failed_attempts, c.expires_at, c.verified_at, s.totp_secret_encrypted, s.active, s.last_totp_counter "
            "FROM totp_challenges c JOIN staff s ON s.staff_id = c.staff_id "
            "WHERE c.challenge_id = %s FOR UPDATE OF c, s",
            (challenge_id,),
        ).fetchone()
        if not challenge or challenge[0] != payload["sub"] or challenge[5] is not True:
            raise HTTPException(status_code=401, detail="Invalid or expired pre-authentication token")
        if challenge[3] is not None or challenge[2] <= datetime.now(timezone.utc):
            raise HTTPException(status_code=401, detail="Invalid or expired pre-authentication token")
        if challenge[1] >= TOTP_MAX_ATTEMPTS:
            raise HTTPException(status_code=429, detail="Too many invalid TOTP attempts")
        if not challenge[4]:
            raise HTTPException(status_code=503, detail="MFA is not available")
        secret = _decrypt_totp_secret(challenge[4])
        matched_counter = matching_totp_counter(secret, body.code)
        if matched_counter is None or (challenge[6] is not None and matched_counter <= challenge[6]):
            attempts = challenge[1] + 1
            conn.execute("UPDATE totp_challenges SET failed_attempts = %s WHERE challenge_id = %s", (attempts, challenge_id))
            conn.commit()
            if attempts >= TOTP_MAX_ATTEMPTS:
                raise HTTPException(status_code=429, detail="Too many invalid TOTP attempts")
            raise HTTPException(status_code=401, detail="Invalid TOTP code")
        conn.execute("UPDATE staff SET last_totp_counter = %s WHERE staff_id = %s", (matched_counter, challenge[0]))
        conn.execute("UPDATE totp_challenges SET verified_at = now() WHERE challenge_id = %s", (challenge_id,))
    return {"access_token": make_token(payload["sub"], "staff", payload.get("role")), "token_type": "bearer"}


@app.get("/api/v1/consents")
def list_consents(user: dict = Depends(current_user)) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT consent_id, consent_purpose, consent_version, consent_status, given_at, withdrawn_at, capture_method FROM consents WHERE user_pid = %s ORDER BY given_at",
            (user["user_pid"],),
        ).fetchall()
    return [dict(zip(("consent_id", "consent_purpose", "consent_version", "consent_status", "given_at", "withdrawn_at", "capture_method"), row)) for row in rows]


@app.post("/api/v1/consents", status_code=201)
def create_consent(body: ConsentCreate, user: dict = Depends(current_user)) -> dict:
    if body.status == "Refused":
        # A refusal ends any earlier agreement for the same purpose.
        with db() as conn:
            conn.execute(
                "UPDATE consents SET consent_status='Withdrawn', withdrawn_at=now() "
                "WHERE user_pid=%s AND consent_purpose=%s AND consent_status='Given'",
                (user["user_pid"], body.consent_purpose),
            )
        return {"consent_id": None, "consent_status": "Refused"}
    with db() as conn:
        next_id = conn.execute("SELECT 'CS-' || lpad((coalesce(max(substring(consent_id from 4)::int),0)+1)::text,5,'0') FROM consents").fetchone()[0]
        row = conn.execute(
            "INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method) VALUES (%s,%s,%s,%s,'Given',now(),%s) RETURNING consent_id, consent_status",
            (next_id, user["user_pid"], body.consent_purpose, body.consent_version, body.capture_method),
        ).fetchone()
    return {"consent_id": row[0], "consent_status": row[1]}


@app.post("/api/v1/consents/{consent_id}/withdraw")
def withdraw_consent(consent_id: str, user: dict = Depends(current_user)) -> dict:
    with db() as conn:
        row = conn.execute(
            "UPDATE consents SET consent_status='Withdrawn', withdrawn_at=now() WHERE consent_id=%s AND user_pid=%s AND consent_status='Given' RETURNING consent_id, consent_status",
            (consent_id, user["user_pid"]),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Consent not found")
    return {"consent_id": row[0], "consent_status": row[1]}


def _require_health_consent(conn: psycopg.Connection, user_pid: str) -> str:
    consent = conn.execute(
        "SELECT consent_status, consent_version FROM consents "
        "WHERE user_pid=%s AND consent_purpose='Health data' "
        "ORDER BY given_at DESC, consent_id DESC LIMIT 1",
        (user_pid,),
    ).fetchone()
    if not consent or consent[0] != "Given":
        raise HTTPException(status_code=403, detail="Active health-data consent required")
    return consent[1]


@app.get("/api/v1/health/profile")
def get_health_profile(user: dict = Depends(current_user)) -> dict:
    with db() as conn:
        _require_health_consent(conn, user["user_pid"])
        row = conn.execute(
            "SELECT user_pid,cancer_type,care_phase,diagnosis_period_band,diagnosis_year,facility_type,"
            "fertility_info_interest,health_consent_version,updated_at FROM health_profiles WHERE user_pid=%s",
            (user["user_pid"],),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Health profile not found")
        treatments = conn.execute(
            "SELECT treatment_type FROM health_profile_treatments WHERE user_pid=%s ORDER BY treatment_type",
            (user["user_pid"],),
        ).fetchall()
    result = dict(zip(("user_pid", "cancer_type", "care_phase", "diagnosis_period_band", "diagnosis_year", "facility_type", "fertility_info_interest", "health_consent_version", "updated_at"), row))
    result["treatment_types"] = [treatment[0] for treatment in treatments]
    return result


@app.put("/api/v1/health/profile")
def save_health_profile(body: HealthProfileUpsert, user: dict = Depends(current_user)) -> dict:
    if body.diagnosis_year is not None and body.diagnosis_year > datetime.now(timezone.utc).year:
        raise HTTPException(status_code=422, detail="Diagnosis year cannot be in the future")
    with db() as conn:
        consent_version = _require_health_consent(conn, user["user_pid"])
        row = conn.execute(
            "INSERT INTO health_profiles (user_pid,cancer_type,care_phase,diagnosis_period_band,diagnosis_year,"
            "facility_type,fertility_info_interest,health_consent_version) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (user_pid) DO UPDATE SET cancer_type=EXCLUDED.cancer_type,care_phase=EXCLUDED.care_phase,"
            "diagnosis_period_band=EXCLUDED.diagnosis_period_band,diagnosis_year=EXCLUDED.diagnosis_year,"
            "facility_type=EXCLUDED.facility_type,fertility_info_interest=EXCLUDED.fertility_info_interest,"
            "health_consent_version=EXCLUDED.health_consent_version,updated_at=now() "
            "RETURNING user_pid,cancer_type,care_phase,diagnosis_period_band,diagnosis_year,facility_type,"
            "fertility_info_interest,health_consent_version,updated_at",
            (user["user_pid"], body.cancer_type, body.care_phase.value, body.diagnosis_period_band,
             body.diagnosis_year, body.facility_type, body.fertility_info_interest, consent_version),
        ).fetchone()
        conn.execute("DELETE FROM health_profile_treatments WHERE user_pid=%s", (user["user_pid"],))
        for treatment in dict.fromkeys(body.treatment_types):
            conn.execute(
                "INSERT INTO health_profile_treatments (user_pid,treatment_type) VALUES (%s,%s)",
                (user["user_pid"], treatment),
            )
    result = dict(zip(("user_pid", "cancer_type", "care_phase", "diagnosis_period_band", "diagnosis_year", "facility_type", "fertility_info_interest", "health_consent_version", "updated_at"), row))
    result["treatment_types"] = list(dict.fromkeys(body.treatment_types))
    return result


@app.get("/api/v1/health/checkins")
def list_health_checkins(user: dict = Depends(current_user)) -> list[dict]:
    with db() as conn:
        _require_health_consent(conn, user["user_pid"])
        rows = conn.execute(
            "SELECT h.checkin_id,h.checkin_date,COALESCE(array_agg(s.side_effect ORDER BY s.side_effect) "
            "FILTER (WHERE s.side_effect IS NOT NULL),ARRAY[]::varchar[]) "
            "FROM health_checkins h LEFT JOIN checkin_side_effects s ON s.checkin_id=h.checkin_id "
            "WHERE h.user_pid=%s GROUP BY h.checkin_id ORDER BY h.checkin_date DESC,h.checkin_id DESC",
            (user["user_pid"],),
        ).fetchall()
    return [dict(zip(("checkin_id", "checkin_date", "side_effects"), row)) for row in rows]


@app.post("/api/v1/health/checkins", status_code=201)
def create_health_checkin(body: HealthCheckinCreate, user: dict = Depends(current_user)) -> dict:
    side_effects = list(dict.fromkeys(effect.value for effect in body.side_effects))
    with db() as conn:
        _require_health_consent(conn, user["user_pid"])
        checkin = conn.execute(
            "INSERT INTO health_checkins (user_pid,checkin_date) VALUES (%s,%s) RETURNING checkin_id,checkin_date",
            (user["user_pid"], body.checkin_date),
        ).fetchone()
        for effect in side_effects:
            conn.execute(
                "INSERT INTO checkin_side_effects (checkin_id,side_effect) VALUES (%s,%s)",
                (checkin[0], effect),
            )
    return {"checkin_id": str(checkin[0]), "checkin_date": checkin[1], "side_effects": side_effects}


@app.get("/api/v1/organisations")
def list_organisations(
    governorate: str | None = Query(default=None, pattern=r"^TN-[0-9]{2}$"),
    service_type: str | None = Query(default=None, max_length=30),
    user: dict = Depends(current_user),
) -> list[dict]:
    filters, params = ["TRUE"], []
    if governorate:
        filters.append("o.governorate=%s")
        params.append(governorate)
    if service_type:
        filters.append("o.service_type=%s")
        params.append(service_type)
    with db() as conn:
        rows = conn.execute(
            "SELECT o.org_id,o.org_name,o.service_type,o.governorate,o.contact_phone,o.address,o.cost,o.verified_date,"
            "coalesce(array_agg(l.language ORDER BY l.language) FILTER (WHERE l.language IS NOT NULL), '{}') "
            "FROM organisations o LEFT JOIN organisation_languages l USING (org_id) WHERE "
            + " AND ".join(filters) + " GROUP BY o.org_id ORDER BY o.org_name",
            params,
        ).fetchall()
    keys = ("org_id", "org_name", "service_type", "governorate", "contact_phone", "address", "cost", "verified_date", "languages")
    return [dict(zip(keys, row)) for row in rows]


@app.get("/api/v1/library")
def list_library(
    language: Literal["Darija", "French", "MSA"] | None = None,
    topic: str | None = Query(default=None, max_length=50),
    q: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(current_user),
) -> list[dict]:
    filters = [
        "approval_status='Clinically approved'",
        "(is_fictional=FALSE OR %s=TRUE)",
        "(expiry_date IS NULL OR expiry_date >= CURRENT_DATE)",
    ]
    params: list[object] = [DEMO_MODE]
    if language:
        filters.append("language=%s")
        params.append(language)
    if topic:
        filters.append("topic ILIKE %s")
        params.append(topic)
    if q:
        filters.append("(title ILIKE %s OR topic ILIKE %s OR content_text ILIKE %s)")
        pattern = f"%{q.strip()}%"
        params.extend((pattern, pattern, pattern))
    params.extend((limit, offset))
    with db() as conn:
        rows = conn.execute(
            "SELECT content_id,title,topic,language,content_version,is_fictional,expiry_date FROM kb_items WHERE "
            + " AND ".join(filters)
            + " ORDER BY language,title,content_id LIMIT %s OFFSET %s",
            params,
        ).fetchall()
    items = []
    for row in rows:
        item = dict(zip(("content_id", "title", "topic", "language", "content_version", "is_fictional", "expiry_date"), row))
        item["demo_only"] = bool(item["is_fictional"] and DEMO_MODE)
        item["display_notice"] = "CONTENU FICTIF — DÉMONSTRATION UNIQUEMENT; ne pas utiliser comme conseil médical." if item["demo_only"] else None
        items.append(item)
    return items


@app.get("/api/v1/library/{content_id}")
def get_library_item(content_id: str, user: dict = Depends(current_user)) -> dict:
    with db() as conn:
        row = conn.execute(
            "SELECT content_id,title,topic,content_text,language,source_type,source_reference,evidence_level,"
            "local_applicability,review_date,expiry_date,content_version,is_fictional FROM kb_items "
            "WHERE content_id=%s AND approval_status='Clinically approved' AND (is_fictional=FALSE OR %s=TRUE) "
            "AND (expiry_date IS NULL OR expiry_date >= CURRENT_DATE)",
            (content_id, DEMO_MODE),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Published library item not found")
    item = dict(zip(("content_id", "title", "topic", "content_text", "language", "source_type", "source_reference", "evidence_level", "local_applicability", "review_date", "expiry_date", "content_version", "is_fictional"), row))
    item["demo_only"] = bool(item["is_fictional"] and DEMO_MODE)
    item["display_notice"] = "CONTENU FICTIF — DÉMONSTRATION UNIQUEMENT; ne pas utiliser comme conseil médical." if item["demo_only"] else None
    return item


@app.post("/api/v1/data-requests/{request_id}/close")
def close_deletion_request(request_id: str, body: DeletionClose, staff: dict = Depends(current_staff)) -> dict:
    if staff["role"] != "Data steward":
        raise HTTPException(status_code=403, detail="Data steward role required")
    # staff_id comes from the verified JWT dependency, never from body.
    with db() as conn:
        try:
            conn.execute("SELECT execute_deletion_request(%s,%s)", (request_id, staff["staff_id"]))
        except psycopg.Error as exc:
            if "Only an active Data steward" in str(exc):
                raise HTTPException(status_code=403, detail="Data steward role required")
            raise HTTPException(status_code=404, detail="Open deletion request not found")
    return {"request_id": request_id, "status": "Closed", "executed_by": staff["staff_id"], "outcome": body.outcome}


# Imported last: companion.py reuses the helpers above.
from backend.companion import router as companion_router  # noqa: E402

app.include_router(companion_router)
from backend.account import router as account_router  # noqa: E402

app.include_router(account_router)
from backend.backoffice import router as backoffice_router  # noqa: E402

app.include_router(backoffice_router)
