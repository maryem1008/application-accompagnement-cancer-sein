"""Create a back-office account: python tools/create_staff.py"""
import base64, getpass, os, sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line:
        key, value = line.split("=", 1)
        os.environ[key] = value
password = getpass.getpass("PostgreSQL password (user postgres): ")
os.environ["DATABASE_URL"] = f"postgresql://postgres:{quote(password, safe='')}@localhost:5432/cancer_sein"
sys.path.insert(0, str(ROOT))
from backend.app import db, encrypt_totp_secret, password_hasher  # noqa: E402

ROLES = {"1": ("DS", "Data steward"), "2": ("CR", "Clinical reviewer"), "3": ("SR", "Safety reviewer"), "4": ("CT", "Content team")}
prefix, role = ROLES[input("Role (1 Data steward, 2 Clinical reviewer, 3 Safety reviewer, 4 Content team): ").strip()]
login = input("Login (fictional, e.g. steward@example.invalid): ").strip()
secret_password = getpass.getpass("Account password (10 characters minimum): ")
if not login or len(secret_password) < 10:
    sys.exit("Login empty or password too short. Nothing created.")
totp = base64.b32encode(os.urandom(20)).decode()
with db() as conn:
    number = conn.execute("SELECT coalesce(max(right(staff_id,2)::int),0)+1 FROM staff WHERE staff_id LIKE %s", (prefix + "-%",)).fetchone()[0]
    conn.execute("INSERT INTO staff (staff_id,login,password_hash,role,totp_secret_encrypted,mfa_enabled) VALUES (%s,%s,%s,%s,%s,TRUE)",
                 (f"{prefix}-{number:02d}", login, password_hasher.hash(secret_password), role, encrypt_totp_secret(totp)))
print(f"Account {prefix}-{number:02d} created.\nAdd this key to Google Authenticator (time based), then keep it private:\n{totp}")
