"""Creates .env with random development secrets. Never commit .env."""
import base64, os, secrets
from pathlib import Path

path = Path(__file__).resolve().parent.parent / ".env"
if path.exists():
    raise SystemExit(".env already exists, nothing changed")
fernet = lambda: base64.urlsafe_b64encode(os.urandom(32)).decode()
path.write_text(
    f"POSTGRES_PASSWORD={secrets.token_hex(16)}\nJWT_SECRET={secrets.token_hex(32)}\n"
    f"PHONE_HASH_HMAC_KEY={secrets.token_hex(32)}\nTOTP_ENCRYPTION_KEY={fernet()}\n"
    f"PII_ENCRYPTION_KEY={fernet()}\n"
)
print(".env created")
