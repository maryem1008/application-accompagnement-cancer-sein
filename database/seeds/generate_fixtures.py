#!/usr/bin/env python3
"""Generate clearly fictional PostgreSQL seed SQL using externally supplied keys."""
import hashlib
import hmac
import os
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "fixtures.sql"
BASE = "https://example.invalid/cancer-sein-fixture/"

def uid(kind: str, number: int) -> str:
    return str(uuid5(NAMESPACE_URL, f"{BASE}{kind}/{number}"))

def q(value: str | None) -> str:
    if value is None:
        return "NULL"
    return "'" + value.replace("'", "''") + "'"

def main() -> None:
    hmac_key = os.environ.get("PHONE_HASH_HMAC_KEY", "")
    if len(hmac_key.encode("utf-8")) < 32:
        raise SystemExit("PHONE_HASH_HMAC_KEY must be supplied externally and contain at least 32 bytes")
    pii_key = os.environ.get("PII_ENCRYPTION_KEY", "")
    try:
        phone_cipher = Fernet(pii_key.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError) as exc:
        raise SystemExit("PII_ENCRYPTION_KEY must be supplied externally as a valid Fernet key") from exc
    lines = ["BEGIN;", "-- Données fictives; identifiants stables, aucune donnée réelle de patiente.", "SET CONSTRAINTS ALL DEFERRED;"]
    lines.append("INSERT INTO staff (staff_id, login, password_hash, role, mfa_enabled) VALUES ('DS-01','data.steward@example.invalid','$2b$12$fictionalhashnotusable','Data steward',TRUE),('CR-01','clinical.reviewer@example.invalid','$2b$12$fictionalhashnotusable','Clinical reviewer',TRUE),('SR-01','safety.reviewer@example.invalid','$2b$12$fictionalhashnotusable','Safety reviewer',TRUE),('CT-01','content.team@example.invalid','$2b$12$fictionalhashnotusable','Content team',TRUE),('AD-01','admin@example.invalid','$2b$12$fictionalhashnotusable','Admin',TRUE);")
    for i in range(1, 31):
        org = f"ORG-{i:03d}"
        gov = f"TN-{(i % 24) + 1:02d}"
        lines.append(f"INSERT INTO organisations (org_id,org_name,service_type,governorate,contact_phone,address,cost,verified_date,verification_method) VALUES ({q(org)}, {q('Fictif service ' + str(i))}, 'PROVISOIRE', {q(gov)}, {q('+21600000000')}, {q('Adresse fictive ' + str(i))}, 'Unknown', DATE '2026-01-01', 'Phone call');")
        lines.append(f"INSERT INTO organisation_languages (org_id,language) VALUES ({q(org)},'French'),({q(org)},'MSA'),({q(org)},'Darija');")
    for i in range(1, 51):
        cid = f"KB-{i:04d}"
        lang = ['French','MSA','Darija'][i % 3]
        lines.append(f"INSERT INTO kb_items (content_id,clinical_reviewer,title,topic,content_text,language,source_type,source_reference,content_version,approval_status,review_date,expiry_date,is_fictional) VALUES ({q(cid)},'CR-01',{q('Fiche fictive ' + str(i))},'PROVISOIRE',{q('Contenu fictif – non validé. Exemple pédagogique ' + str(i))},{q(lang)},'PROVISOIRE',{q('Source fictive ' + str(i))},'v0.1','Clinically approved',DATE '2026-01-01',DATE '2027-01-01',TRUE);")
    for i in range(1, 4):
        lines.append(f"INSERT INTO game_modules (module_id,title,topic) VALUES ('GM-{i:02d}',{q('Module fictif ' + str(i))},'PROVISOIRE');")
    for i in range(1, 201):
        pid = uid('user', i)
        gov = f"TN-{(i % 24) + 1:02d}"
        lang = ['French','MSA','Darija','Mixed'][i % 4]
        day = date(2026, 1, 1) + timedelta(days=i % 300)
        phone_number = f"+216900{i:07d}"
        phone_hash = hmac.new(hmac_key.encode("utf-8"), phone_number.encode("utf-8"), hashlib.sha256).hexdigest()
        encrypted_phone = phone_cipher.encrypt(phone_number.encode("utf-8")).hex()
        lines.append(f"INSERT INTO users (user_pid,age_band,governorate,preferred_language,access_channel,registration_date,last_active_date,age_confirmed_18plus) VALUES ('{pid}','{['18–29','30–39','40–49','50–59','60+'][i%5]}','{gov}','{lang}','App',DATE '{day.isoformat()}',DATE '{(day+timedelta(days=1)).isoformat()}',TRUE);")
        lines.append(f"INSERT INTO identities (user_pid,phone_number_encrypted,phone_hash,display_name_encrypted) VALUES ('{pid}',decode('{encrypted_phone}','hex'),'{phone_hash}',decode('00','hex'));")
        lines.append(f"INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method) VALUES ('CS-{i:05d}','{pid}','Service use','v1.0','Given',TIMESTAMPTZ '2026-01-01 00:00:00+00','In-app');")
    for i in range(1, 101):
        pid = uid('user', i)
        lines.append(f"INSERT INTO health_profiles (user_pid,cancer_type,care_phase,diagnosis_period_band,diagnosis_year,facility_type,fertility_info_interest,health_consent_version) VALUES ('{pid}','Breast','PROVISOIRE','<1 yr',2025,'Public hospital',FALSE,'v1.0');")
    for i in range(1, 501):
        pid = uid('user', ((i - 1) % 200) + 1)
        sid = uid('session', ((i - 1) // 5) + 1)
        lines.append(f"INSERT INTO chat_sessions (session_id,user_pid,channel,started_at) VALUES ('{sid}','{pid}','App',TIMESTAMPTZ '2026-01-01 00:00:00+00') ON CONFLICT DO NOTHING;")
        cid = f"KB-{((i - 1) % 50) + 1:04d}"
        lines.append(f"INSERT INTO messages (session_id,content_id,sender_role,message_text,detected_language,topic_tag,kb_version) VALUES ('{sid}','{cid}','User',{q('Message fictif ' + str(i))},'French','PROVISOIRE','KB-20260101');")
    lines.append("COMMIT;")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"generated={OUT}")
    print("users=200 kb_items=50 organisations=30 messages=500")

if __name__ == '__main__':
    main()
