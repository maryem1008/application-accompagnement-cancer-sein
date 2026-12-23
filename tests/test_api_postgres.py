import os
import uuid
import unittest

import psycopg
from fastapi.testclient import TestClient
from argon2 import PasswordHasher

os.environ.setdefault("DATABASE_URL", "postgresql://postgres@localhost/cancer_sein_test")
os.environ.setdefault("JWT_SECRET", "test-only-api-secret-32-bytes-minimum")

from backend.app import app, db, make_token, password_hasher


class ApiPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.user1 = str(uuid.uuid4())
        cls.user2 = str(uuid.uuid4())
        cls.staff = "TS-07"
        with db() as conn:
            conn.execute("DELETE FROM data_requests WHERE request_id='REQ-997'")
            conn.execute("DELETE FROM consents WHERE consent_id='CS-99801'")
            conn.execute("DELETE FROM users WHERE user_pid IN (SELECT user_pid FROM identities WHERE phone_hash IN (%s,%s))", ('c'*64,'d'*64))
            conn.execute("DELETE FROM staff WHERE staff_id=%s", (cls.staff,))
            conn.execute("INSERT INTO users (user_pid,age_band,governorate,preferred_language,age_confirmed_18plus) VALUES (%s,'30–39','TN-11','French',TRUE),(%s,'40–49','TN-12','MSA',TRUE)", (cls.user1, cls.user2))
            conn.execute("INSERT INTO identities (user_pid,phone_number_encrypted,phone_hash) VALUES (%s,decode('00','hex'),%s),(%s,decode('00','hex'),%s)", (cls.user1,'c'*64,cls.user2,'d'*64))
            conn.execute("INSERT INTO staff (staff_id,login,password_hash,role,mfa_enabled) VALUES (%s,%s,%s,'Data steward',FALSE)", (cls.staff,'test.data.steward@example.invalid', password_hasher.hash('correct-password')))
            conn.execute("INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method) VALUES ('CS-99801',%s,'Service use','v1.0','Given',now(),'In-app')", (cls.user1,))
            conn.execute("INSERT INTO data_requests (request_id,user_pid,handled_by,record_type,received_at) VALUES ('REQ-997',%s,%s,'Deletion request',CURRENT_DATE)", (cls.user1,cls.staff))

    @classmethod
    def tearDownClass(cls):
        with db() as conn:
            conn.execute("DELETE FROM users WHERE user_pid IN (%s,%s)", (cls.user1, cls.user2))
            conn.execute("UPDATE data_requests SET handled_by=NULL WHERE request_id='REQ-997'")
            conn.execute("DELETE FROM data_requests WHERE request_id='REQ-997'")
            conn.execute("DELETE FROM staff WHERE staff_id=%s", (cls.staff,))

    def test_staff_login_returns_jwt_with_staff_identity(self):
        response = self.client.post('/api/v1/staff-auth/login', json={'login':'test.data.steward@example.invalid','password':'correct-password'})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn('access_token', payload)
        self.assertNotIn('staff_id', payload)

    def test_consent_isolated_to_authenticated_user(self):
        token = make_token(self.user1, 'user')
        response = self.client.get('/api/v1/consents', headers={'Authorization':f'Bearer {token}'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row['consent_id'] for row in response.json()], ['CS-99801'])

    def test_health_and_staff_tokens_cannot_cross_roles(self):
        staff_token = make_token(self.staff, 'staff', 'Data steward')
        response = self.client.get('/api/v1/consents', headers={'Authorization':f'Bearer {staff_token}'})
        self.assertEqual(response.status_code, 403)

    def test_deletion_uses_staff_identity_from_jwt_not_body(self):
        token = make_token(self.staff, 'staff', 'Data steward')
        response = self.client.post('/api/v1/data-requests/REQ-997/close', headers={'Authorization':f'Bearer {token}'}, json={'staff_id':'AD-01','outcome':'approved'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['executed_by'], self.staff)
        with db() as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM users WHERE user_pid=%s", (self.user1,)).fetchone())
            self.assertIsNotNone(conn.execute("SELECT closed_at FROM data_requests WHERE request_id='REQ-997'").fetchone()[0])

    def test_missing_token_is_rejected(self):
        response = self.client.get('/api/v1/consents')
        self.assertEqual(response.status_code, 401)


if __name__ == '__main__':
    unittest.main(verbosity=2)
