"""Load the fictional directory and library data: python tools/load_demo.py"""
import getpass
from pathlib import Path
from urllib.parse import quote

import psycopg

sql = (Path(__file__).resolve().parent.parent / "database" / "demo_data.sql").read_text(encoding="utf-8")
password = getpass.getpass("PostgreSQL password (user postgres): ")
url = f"postgresql://postgres:{quote(password, safe='')}@localhost:5432/cancer_sein"
with psycopg.connect(url, client_encoding="utf8") as conn:
    conn.execute(sql)
print("Demo data loaded.")
