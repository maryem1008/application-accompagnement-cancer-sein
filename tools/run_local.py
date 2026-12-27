"""Run the API on Windows without Docker: python tools/run_local.py"""
import getpass, os, subprocess, sys
from pathlib import Path
from urllib.parse import quote

import psycopg
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
DB = "cancer_sein"

if not (ROOT / ".env").exists():
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_env.py")], check=True)
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line:
        key, value = line.split("=", 1)
        os.environ[key] = value

password = getpass.getpass("PostgreSQL password (user postgres): ")
base = f"postgresql://postgres:{quote(password, safe='')}@localhost:5432/"

with psycopg.connect(base + "postgres", autocommit=True) as conn:
    if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,)).fetchone():
        conn.execute(f"CREATE DATABASE {DB} ENCODING 'UTF8' TEMPLATE template0")

with psycopg.connect(base + DB, autocommit=True, client_encoding="utf8") as conn:
    if not conn.execute("SELECT to_regclass('public.users')").fetchone()[0]:
        with conn.transaction():
            for sql in sorted((ROOT / "database" / "migrations").glob("*.sql")):
                print("Applying", sql.name)
                conn.execute(sql.read_text(encoding="utf-8"))

os.environ.update(DATABASE_URL=base + DB, SMS_MODE="simulated", DEMO_MODE="true")
sys.path.insert(0, str(ROOT))
uvicorn.run("backend.app:app", host="127.0.0.1", port=8000)
