"""Back-office tests. Needs DATABASE_URL pointing to a TEST database, and: pip install httpx"""
import os, secrets, unittest

from cryptography.fernet import Fernet

for name, value in (("JWT_SECRET", "x" * 40), ("PHONE_HASH_HMAC_KEY", "y" * 40),
                    ("TOTP_ENCRYPTION_KEY", Fernet.generate_key().decode()), ("PII_ENCRYPTION_KEY", Fernet.generate_key().decode())):
    os.environ.setdefault(name, value)

from fastapi.testclient import TestClient
from backend.app import app, db, make_token

client = TestClient(app)


def staff(staff_id, role):
    with db() as conn:
        conn.execute("INSERT INTO staff (staff_id,login,password_hash,role) VALUES (%s,%s,'x',%s) ON CONFLICT DO NOTHING",
                     (staff_id, staff_id + "@example.invalid", role))
    return {"Authorization": "Bearer " + make_token(staff_id, "staff", role)}


class BackofficeTest(unittest.TestCase):
    def test_card_needs_clinical_approval(self):
        team, reviewer = staff("CT-81", "Content team"), staff("CR-81", "Clinical reviewer")
        card = dict(title="Test " + secrets.token_hex(4), topic="Test", content_text="Fictif", language="French", source_reference="Fictif")
        first = client.post("/api/v1/backoffice/content", headers=team, json=card).json()["content_id"]
        url = f"/api/v1/backoffice/content/{first}/decision"
        self.assertEqual(client.post(url, headers=team, json={"approve": True}).status_code, 403)
        self.assertEqual(client.post(url, headers=reviewer, json={"approve": True}).status_code, 200)
        second = client.post("/api/v1/backoffice/content", headers=team, json={**card, "replaces": first}).json()
        self.assertEqual(second["content_version"], "v1.1")
        client.post(f"/api/v1/backoffice/content/{second['content_id']}/decision", headers=reviewer, json={"approve": True})
        status = {c["content_id"]: c["approval_status"] for c in client.get("/api/v1/backoffice/content", headers=team).json()}
        self.assertEqual((status[first], status[second["content_id"]]), ("Retired", "Clinically approved"))
        with db() as conn:
            conn.execute("DELETE FROM kb_items WHERE content_id IN (%s,%s)", (first, second["content_id"]))

    def test_old_verification_is_flagged(self):
        team = staff("CT-81", "Content team")
        body = dict(org_name="Service fictif", service_type="Test", governorate="TN-11", contact_phone="+21600000000",
                    verification_method="Phone call")
        org = client.post("/api/v1/backoffice/organisations", headers=team, json=body).json()["org_id"]
        with db() as conn:
            conn.execute("UPDATE organisations SET verified_date=CURRENT_DATE-400 WHERE org_id=%s", (org,))
        stale = lambda: next(o["stale"] for o in client.get("/api/v1/backoffice/organisations", headers=team).json() if o["org_id"] == org)
        self.assertTrue(stale())
        client.put(f"/api/v1/backoffice/organisations/{org}", headers=team, json=body)
        self.assertFalse(stale())
        with db() as conn:
            conn.execute("DELETE FROM organisations WHERE org_id=%s", (org,))


if __name__ == "__main__":
    unittest.main()
