from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Generator

import jwt
import psycopg
from argon2 import PasswordHasher
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres@localhost/cancer_sein_test")
JWT_SECRET = os.getenv("JWT_SECRET", "development-only-change-me")
JWT_ALGORITHM = "HS256"
JWT_MINUTES = int(os.getenv("JWT_MINUTES", "30"))
TOTP_ENCRYPTION_KEY = os.getenv("TOTP_ENCRYPTION_KEY")
TOTP_CHALLENGE_MINUTES = 5
TOTP_MAX_ATTEMPTS = 5

app = FastAPI(title="Application cancer du sein API", version="0.1.0")
security = HTTPBearer(auto_error=False)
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


def valid_totp(secret: str, code: str) -> bool:
    now = int(time.time())
    return any(hmac.compare_digest(totp_code(secret, now + drift), code) for drift in (-30, 0, 30))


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


class TotpVerify(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ConsentCreate(BaseModel):
    consent_purpose: str
    consent_version: str
    status: str = Field(pattern="^(Given|Refused)$")
    capture_method: str = "In-app"


class DeletionClose(BaseModel):
    outcome: str | None = None


@app.on_event("startup")
def validate_security_configuration() -> None:
    _fernet()


@app.get("/health")
def health() -> dict:
    with db() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


@app.post("/api/v1/staff-auth/login")
def staff_login(body: StaffLogin) -> dict:
    with db() as conn:
        row = conn.execute(
            "SELECT staff_id, password_hash, role, active, mfa_enabled FROM staff WHERE login = %s",
            (body.login,),
        ).fetchone()
    if not row or not row[3]:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    try:
        password_hasher.verify(row[1], body.password)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid credentials")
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
            "SELECT c.staff_id, c.failed_attempts, c.expires_at, c.verified_at, s.totp_secret_encrypted, s.active "
            "FROM totp_challenges c JOIN staff s ON s.staff_id = c.staff_id "
            "WHERE c.challenge_id = %s FOR UPDATE",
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
        if not valid_totp(secret, body.code):
            attempts = challenge[1] + 1
            conn.execute("UPDATE totp_challenges SET failed_attempts = %s WHERE challenge_id = %s", (attempts, challenge_id))
            conn.commit()
            if attempts >= TOTP_MAX_ATTEMPTS:
                raise HTTPException(status_code=429, detail="Too many invalid TOTP attempts")
            raise HTTPException(status_code=401, detail="Invalid TOTP code")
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
        status_value = "Expired"
    else:
        status_value = "Given"
    with db() as conn:
        next_id = conn.execute("SELECT 'CS-' || lpad((coalesce(max(substring(consent_id from 4)::int),0)+1)::text,5,'0') FROM consents").fetchone()[0]
        row = conn.execute(
            "INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method) VALUES (%s,%s,%s,%s,%s,now(),%s) RETURNING consent_id, consent_status",
            (next_id, user["user_pid"], body.consent_purpose, body.consent_version, status_value, body.capture_method),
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
