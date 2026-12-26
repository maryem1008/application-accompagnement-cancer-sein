import os
import base64
import hashlib
import hmac
import secrets
import uuid
import unittest
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient
from argon2 import PasswordHasher
from cryptography.fernet import Fernet

os.environ.setdefault("DATABASE_URL", "postgresql://postgres@localhost/cancer_sein_test")
os.environ.setdefault("JWT_SECRET", "test-only-api-secret-32-bytes-minimum")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("PII_ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("PHONE_HASH_HMAC_KEY", "test-only-phone-hmac-key-32-bytes")


def expected_phone_hash(phone_number):
    return hmac.new(os.environ["PHONE_HASH_HMAC_KEY"].encode(), phone_number.encode(), hashlib.sha256).hexdigest()

from backend.app import app, db, encrypt_phone_number, encrypt_totp_secret, make_token, password_hasher, totp_code, validate_security_configuration


class ApiPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.user1 = str(uuid.uuid4())
        cls.user2 = str(uuid.uuid4())
        cls.profile_user = str(uuid.uuid4())
        cls.login_user = str(uuid.uuid4())
        cls.staff = "TS-07"
        cls.mfa_staff = "TS-08"
        cls.totp_secret = base64.b32encode(os.urandom(10)).decode().rstrip("=")
        cls.registration_phone = "+2169" + str(secrets.randbelow(10_000_000)).zfill(7)
        cls.registration_hash = expected_phone_hash(cls.registration_phone)
        cls.login_phone = "+2169" + str(secrets.randbelow(10_000_000)).zfill(7)
        cls.login_hash = expected_phone_hash(cls.login_phone)
        cls.login_legacy_hash = hashlib.sha256(cls.login_phone.encode()).hexdigest()
        cls.user1_hash = expected_phone_hash("+216900000001")
        cls.user2_hash = expected_phone_hash("+216900000002")
        with db() as conn:
            conn.execute("DELETE FROM data_requests WHERE request_id='REQ-997'")
            conn.execute("DELETE FROM consents WHERE consent_id='CS-99801'")
            conn.execute("DELETE FROM kb_items WHERE content_id IN ('KB-9987','KB-9988','KB-9989','KB-9990')")
            conn.execute("DELETE FROM users WHERE user_pid IN (SELECT user_pid FROM identities WHERE phone_hash IN (%s,%s,%s,%s))", (cls.user1_hash,cls.user2_hash,cls.login_hash,cls.login_legacy_hash))
            conn.execute("DELETE FROM totp_challenges WHERE staff_id IN (%s,%s)", (cls.staff, cls.mfa_staff))
            conn.execute("DELETE FROM staff WHERE staff_id IN (%s,%s)", (cls.staff, cls.mfa_staff))
            conn.execute("INSERT INTO users (user_pid,age_band,governorate,preferred_language,age_confirmed_18plus) VALUES (%s,'30–39','TN-11','French',TRUE),(%s,'40–49','TN-12','MSA',TRUE),(%s,'30–39','TN-11','French',TRUE)", (cls.user1, cls.user2, cls.profile_user))
            conn.execute("INSERT INTO identities (user_pid,phone_number_encrypted,phone_hash) VALUES (%s,%s,%s),(%s,%s,%s)", (cls.user1,encrypt_phone_number("+216900000001"),cls.user1_hash,cls.user2,encrypt_phone_number("+216900000002"),cls.user2_hash))
            conn.execute("INSERT INTO users (user_pid,age_band,governorate,preferred_language,age_confirmed_18plus) VALUES (%s,'18–29','TN-11','French',TRUE)", (cls.login_user,))
            conn.execute("INSERT INTO identities (user_pid,phone_number_encrypted,phone_hash) VALUES (%s,%s,%s)", (cls.login_user,encrypt_phone_number(cls.login_phone),cls.login_legacy_hash))
            conn.execute("INSERT INTO staff (staff_id,login,password_hash,role,mfa_enabled) VALUES (%s,%s,%s,'Data steward',FALSE)", (cls.staff,'test.data.steward@example.invalid', password_hasher.hash('correct-password')))
            conn.execute("INSERT INTO staff (staff_id,login,password_hash,role,totp_secret_encrypted,mfa_enabled) VALUES (%s,%s,%s,'Data steward',%s,TRUE)", (cls.mfa_staff,'test.mfa.steward@example.invalid', password_hasher.hash('correct-password'), encrypt_totp_secret(cls.totp_secret)))
            conn.execute("INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method) VALUES ('CS-99801',%s,'Service use','v1.0','Given',now(),'In-app')", (cls.user1,))
            conn.execute("INSERT INTO kb_items (content_id,clinical_reviewer,title,topic,content_text,language,source_type,source_reference,evidence_level,local_applicability,content_version,approval_status,review_date,expiry_date,is_fictional) VALUES "
                         "('KB-9987',%s,'Test Approved Item','test-topic','UNIQUEWORD test fixture, not medical advice','French','PROVISOIRE','test fixture','Moderate','Applies','v1.0','Clinically approved',CURRENT_DATE,NULL,FALSE),"
                         "('KB-9988',%s,'Test Expired Item','test-topic','expired test fixture','French','PROVISOIRE','test fixture','Low','Applies','v1.0','Clinically approved',CURRENT_DATE-10,CURRENT_DATE-1,FALSE),"
                         "('KB-9989',%s,'Test Draft Item','test-topic','draft test fixture','French','PROVISOIRE','test fixture',NULL,NULL,'v1.0','Draft',NULL,NULL,FALSE),"
                         "('KB-9990',%s,'Test Fictional Item','test-topic','fictional test fixture','French','PROVISOIRE','test fixture','Low','Applies','v1.0','Clinically approved',CURRENT_DATE,NULL,TRUE)",
                         (cls.staff, cls.staff, cls.staff, cls.staff))
            conn.execute("INSERT INTO data_requests (request_id,user_pid,handled_by,record_type,received_at) VALUES ('REQ-997',%s,%s,'Deletion request',CURRENT_DATE)", (cls.user1,cls.staff))

    @classmethod
    def tearDownClass(cls):
        with db() as conn:
            conn.execute("DELETE FROM kb_items WHERE content_id IN ('KB-9987','KB-9988','KB-9989','KB-9990')")
            conn.execute("DELETE FROM consents WHERE consent_id='CS-99801' OR user_pid IN (%s,%s,%s,%s) OR user_pid IN (SELECT user_pid FROM identities WHERE phone_hash=%s)", (cls.user1, cls.user2, cls.profile_user, cls.login_user, cls.registration_hash))
            conn.execute("DELETE FROM users WHERE user_pid IN (%s,%s,%s,%s)", (cls.user1, cls.user2, cls.profile_user, cls.login_user))
            conn.execute("UPDATE data_requests SET handled_by=NULL WHERE request_id='REQ-997'")
            conn.execute("DELETE FROM data_requests WHERE request_id='REQ-997'")
            conn.execute("DELETE FROM totp_challenges WHERE staff_id=%s", (cls.mfa_staff,))
            conn.execute("DELETE FROM otp_challenges WHERE phone_hash IN (%s,%s)", (cls.registration_hash, cls.login_hash))
            conn.execute("DELETE FROM users WHERE user_pid IN (SELECT user_pid FROM identities WHERE phone_hash=%s)", (cls.registration_hash,))
            conn.execute("DELETE FROM staff WHERE staff_id=%s", (cls.staff,))
            conn.execute("DELETE FROM staff WHERE staff_id=%s", (cls.mfa_staff,))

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

    def test_refusal_after_agreement_blocks_health_access(self):
        headers = {'Authorization': f"Bearer {make_token(self.profile_user, 'user')}"}
        body = {'consent_purpose': 'Health data', 'consent_version': 'v1.0', 'capture_method': 'In-app'}
        self.client.post('/api/v1/consents', headers=headers, json={**body, 'status': 'Given'})
        self.assertEqual(self.client.get('/api/v1/health/checkins', headers=headers).status_code, 200)
        self.client.post('/api/v1/consents', headers=headers, json={**body, 'status': 'Refused'})
        self.assertEqual(self.client.get('/api/v1/health/checkins', headers=headers).status_code, 403)
        with db() as conn:
            conn.execute("DELETE FROM consents WHERE user_pid=%s AND consent_purpose='Health data'", (self.profile_user,))

    def test_consent_refusal_is_not_recorded(self):
        refusing_user = str(uuid.uuid4())
        token = make_token(refusing_user, 'user')
        headers = {'Authorization': f'Bearer {token}'}
        response = self.client.post('/api/v1/consents', headers=headers, json={
            'consent_purpose': 'Survey', 'consent_version': 'v1.0',
            'status': 'Refused', 'capture_method': 'In-app',
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['consent_status'], 'Refused')
        self.assertIsNone(response.json()['consent_id'])
        with db() as conn:
            count = conn.execute("SELECT count(*) FROM consents WHERE user_pid=%s", (refusing_user,)).fetchone()[0]
        self.assertEqual(count, 0)
        listed = self.client.get('/api/v1/consents', headers=headers)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json(), [])

    def test_existing_user_can_log_in_with_sms_code(self):
        with patch('backend.app.SMS_MODE', 'simulated'):
            request = self.client.post('/api/v1/sms-login/request-code', json={'phone_number': self.login_phone})
            self.assertEqual(request.status_code, 200)
            challenge = request.json()
            self.assertIn('simulated_code', challenge)
            self.assertNotIn(self.login_phone, request.text)
            with db() as conn:
                self.assertEqual(conn.execute("SELECT phone_hash FROM otp_challenges WHERE challenge_id=%s", (challenge['challenge_id'],)).fetchone()[0], self.login_hash)
                self.assertEqual(conn.execute("SELECT phone_hash FROM identities WHERE user_pid=%s", (self.login_user,)).fetchone()[0], self.login_hash)
            response = self.client.post('/api/v1/sms-login/verify-code', json={
                'challenge_id': challenge['challenge_id'], 'code': challenge['simulated_code'],
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user_pid'], self.login_user)
        profile = self.client.get('/api/v1/profile', headers={
            'Authorization': f"Bearer {response.json()['access_token']}",
        })
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()['user_pid'], self.login_user)
        replay = self.client.post('/api/v1/sms-login/verify-code', json={
            'challenge_id': challenge['challenge_id'], 'code': challenge['simulated_code'],
        })
        self.assertEqual(replay.status_code, 401)

    def test_health_and_staff_tokens_cannot_cross_roles(self):
        staff_token = make_token(self.staff, 'staff', 'Data steward')
        response = self.client.get('/api/v1/consents', headers={'Authorization':f'Bearer {staff_token}'})
        self.assertEqual(response.status_code, 403)

    def test_health_profile_and_checkins_require_health_consent(self):
        token = make_token(self.profile_user, 'user')
        headers = {'Authorization': f'Bearer {token}'}
        profile_body = {
            'cancer_type': 'Breast', 'care_phase': 'PROVISOIRE',
            'diagnosis_period_band': 'Prefer not to say', 'diagnosis_year': None,
            'treatment_types': ['Prefer not to say'], 'facility_type': 'Prefer not to say',
            'fertility_info_interest': None,
        }
        self.assertEqual(self.client.get('/api/v1/health/profile', headers=headers).status_code, 403)
        self.assertEqual(self.client.put('/api/v1/health/profile', headers=headers, json=profile_body).status_code, 403)
        self.assertEqual(self.client.get('/api/v1/health/checkins', headers=headers).status_code, 403)
        self.assertEqual(self.client.post('/api/v1/health/checkins', headers=headers, json={
            'checkin_date': '2026-12-23', 'side_effects': ['PROVISOIRE'],
        }).status_code, 403)

        consent = self.client.post('/api/v1/consents', headers=headers, json={
            'consent_purpose': 'Health data', 'consent_version': 'v1.0',
            'status': 'Given', 'capture_method': 'In-app',
        })
        self.assertEqual(consent.status_code, 201)
        invalid_phase = dict(profile_body, care_phase='Unlisted phase')
        self.assertEqual(self.client.put('/api/v1/health/profile', headers=headers, json=invalid_phase).status_code, 422)
        valid_phase = dict(profile_body, care_phase='Diagnosis (PROVISOIRE)')
        saved = self.client.put('/api/v1/health/profile', headers=headers, json=valid_phase)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()['care_phase'], 'Diagnosis (PROVISOIRE)')
        self.assertEqual(saved.json()['health_consent_version'], 'v1.0')
        with db() as conn:
            with self.assertRaises(psycopg.errors.CheckViolation):
                with conn.transaction():
                    conn.execute("UPDATE health_profiles SET care_phase='Unlisted phase' WHERE user_pid=%s", (self.profile_user,))
        read_back = self.client.get('/api/v1/health/profile', headers=headers)
        self.assertEqual(read_back.status_code, 200)
        self.assertEqual(read_back.json()['treatment_types'], ['Prefer not to say'])

        invalid_effect = self.client.post('/api/v1/health/checkins', headers=headers, json={
            'checkin_date': '2026-12-23', 'side_effects': ['Unlisted effect'],
        })
        self.assertEqual(invalid_effect.status_code, 422)
        checkin = self.client.post('/api/v1/health/checkins', headers=headers, json={
            'checkin_date': '2026-12-23', 'side_effects': ['Appetite loss (PROVISOIRE)'],
        })
        self.assertEqual(checkin.status_code, 201)
        with db() as conn:
            with self.assertRaises(psycopg.errors.CheckViolation):
                with conn.transaction():
                    conn.execute("INSERT INTO checkin_side_effects (checkin_id,side_effect) VALUES (%s,'Unlisted effect')", (checkin.json()['checkin_id'],))
        history = self.client.get('/api/v1/health/checkins', headers=headers)
        self.assertEqual(history.status_code, 200)
        created_checkin = next(row for row in history.json() if row['checkin_id'] == checkin.json()['checkin_id'])
        self.assertEqual(created_checkin['side_effects'], ['Appetite loss (PROVISOIRE)'])

        consent_id = consent.json()['consent_id']
        withdrawn = self.client.post(f'/api/v1/consents/{consent_id}/withdraw', headers=headers)
        self.assertEqual(withdrawn.status_code, 200)
        self.assertEqual(self.client.get('/api/v1/health/profile', headers=headers).status_code, 403)
        self.assertEqual(self.client.get('/api/v1/health/checkins', headers=headers).status_code, 403)

    def test_library_filters_and_hides_unpublished_expired_and_fictional_items(self):
        headers = {'Authorization': f'Bearer {make_token(self.user2, "user")}'}
        self.assertEqual(self.client.get('/api/v1/library').status_code, 401)
        response = self.client.get('/api/v1/library', headers=headers, params={
            'language': 'French', 'topic': 'test-topic', 'q': 'UNIQUEWORD',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['content_id'] for item in response.json()], ['KB-9987'])
        self.assertNotIn('content_text', response.json()[0])
        detail = self.client.get('/api/v1/library/KB-9987', headers=headers)
        self.assertEqual(detail.status_code, 200)
        self.assertIn('UNIQUEWORD', detail.json()['content_text'])
        self.assertEqual(detail.json()['source_reference'], 'test fixture')
        for hidden_id in ('KB-9988', 'KB-9989', 'KB-9990'):
            hidden = self.client.get(f'/api/v1/library/{hidden_id}', headers=headers)
            self.assertEqual(hidden.status_code, 404, hidden_id)
        self.assertEqual(self.client.get('/api/v1/library', headers=headers, params={'language': 'MSA'}).json(), [])
        with patch('backend.app.DEMO_MODE', True):
            demo_list = self.client.get('/api/v1/library', headers=headers, params={'topic': 'test-topic'})
            self.assertEqual([item['content_id'] for item in demo_list.json()], ['KB-9987', 'KB-9990'])
            fictional = next(item for item in demo_list.json() if item['content_id'] == 'KB-9990')
            self.assertTrue(fictional['is_fictional'])
            self.assertTrue(fictional['demo_only'])
            self.assertIn('CONTENU FICTIF', fictional['display_notice'])
            fictional_detail = self.client.get('/api/v1/library/KB-9990', headers=headers)
            self.assertEqual(fictional_detail.status_code, 200)
            self.assertTrue(fictional_detail.json()['demo_only'])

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

    def test_profile_read_update_validation_and_user_isolation(self):
        token1 = make_token(self.profile_user, 'user')
        token2 = make_token(self.user2, 'user')
        headers1 = {'Authorization': f'Bearer {token1}'}
        headers2 = {'Authorization': f'Bearer {token2}'}
        profile = self.client.get('/api/v1/profile', headers=headers1)
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(set(profile.json()), {'user_pid', 'age_band', 'governorate', 'preferred_language'})
        self.assertNotIn('phone_number', profile.json())
        updated = self.client.patch('/api/v1/profile', headers=headers1, json={
            'age_band': '50–59', 'governorate': 'TN-83', 'preferred_language': 'Darija',
        })
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['governorate'], 'TN-83')
        other = self.client.get('/api/v1/profile', headers=headers2)
        self.assertEqual(other.json()['age_band'], '40–49')
        self.assertEqual(other.json()['governorate'], 'TN-12')
        invalid = self.client.patch('/api/v1/profile', headers=headers1, json={'governorate': 'TN-99'})
        self.assertEqual(invalid.status_code, 422)
        forbidden_field = self.client.patch('/api/v1/profile', headers=headers1, json={'phone_number': '+21612345678'})
        self.assertEqual(forbidden_field.status_code, 422)

    def test_startup_rejects_missing_required_secrets(self):
        for setting in ('JWT_SECRET', 'TOTP_ENCRYPTION_KEY', 'PII_ENCRYPTION_KEY', 'PHONE_HASH_HMAC_KEY'):
            with self.subTest(setting=setting), patch(f'backend.app.{setting}', None):
                with self.assertRaises(RuntimeError):
                    validate_security_configuration()

    def test_registration_requires_adult_confirmation(self):
        with patch('backend.app.SMS_MODE', 'simulated'):
            response = self.client.post('/api/v1/registration/request-code', json={
                'phone_number': self.registration_phone, 'age_band': '18–29', 'governorate': 'TN-11',
                'preferred_language': 'French', 'age_confirmed_18plus': False,
                'service_consent_given': True, 'service_consent_version': 'v1.0',
            })
        self.assertEqual(response.status_code, 422)

    def test_registration_requires_service_consent_before_sms(self):
        with db() as conn:
            before = conn.execute("SELECT count(*) FROM otp_challenges WHERE phone_hash=%s", (self.registration_hash,)).fetchone()[0]
        with patch('backend.app.SMS_MODE', 'simulated'):
            response = self.client.post('/api/v1/registration/request-code', json={
                'phone_number': self.registration_phone, 'age_band': '18–29', 'governorate': 'TN-11',
                'preferred_language': 'French', 'age_confirmed_18plus': True,
                'service_consent_given': False, 'service_consent_version': 'v1.0',
            })
        self.assertEqual(response.status_code, 422)
        with db() as conn:
            after = conn.execute("SELECT count(*) FROM otp_challenges WHERE phone_hash=%s", (self.registration_hash,)).fetchone()[0]
        self.assertEqual(after, before)

    def test_registration_disabled_by_default_rejects_request(self):
        response = self.client.post('/api/v1/registration/request-code', json={
            'phone_number': self.registration_phone, 'age_band': '18–29', 'governorate': 'TN-11',
            'preferred_language': 'French', 'age_confirmed_18plus': True,
            'service_consent_given': True, 'service_consent_version': 'v1.0',
        })
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('simulated_code', response.text)

    def test_registration_sms_is_expiring_limited_and_encrypts_phone(self):
        with patch('backend.app.SMS_MODE', 'simulated'):
            request = self.client.post('/api/v1/registration/request-code', json={
                'phone_number': self.registration_phone, 'age_band': '18–29', 'governorate': 'TN-11',
                'preferred_language': 'French', 'age_confirmed_18plus': True,
                'service_consent_given': True, 'service_consent_version': 'v2.1',
            })
            self.assertEqual(request.status_code, 200)
            challenge = request.json()
            self.assertIn('simulated_code', challenge)
            self.assertNotIn(self.registration_phone, request.text)
            with db() as conn:
                row = conn.execute("SELECT code_hash,phone_hash FROM otp_challenges WHERE challenge_id=%s", (challenge['challenge_id'],)).fetchone()
                self.assertEqual(row[0], hashlib.sha256(challenge['simulated_code'].encode()).hexdigest())
                self.assertEqual(row[1], self.registration_hash)
                encrypted = conn.execute("SELECT phone_number_encrypted FROM registration_challenges WHERE challenge_id=%s", (challenge['challenge_id'],)).fetchone()[0]
            self.assertNotEqual(encrypted, self.registration_phone.encode())
            for attempt in range(4):
                response = self.client.post('/api/v1/registration/verify-code', json={'challenge_id': challenge['challenge_id'], 'code': '000000'})
                self.assertEqual(response.status_code, 401, attempt)
            response = self.client.post('/api/v1/registration/verify-code', json={'challenge_id': challenge['challenge_id'], 'code': '000000'})
            self.assertEqual(response.status_code, 429)

    def test_registration_expired_code_is_rejected(self):
        with patch('backend.app.SMS_MODE', 'simulated'):
            request = self.client.post('/api/v1/registration/request-code', json={
                'phone_number': self.registration_phone, 'age_band': '30–39', 'governorate': 'TN-12',
                'preferred_language': 'MSA', 'age_confirmed_18plus': True,
                'service_consent_given': True, 'service_consent_version': 'v1.0',
            })
            challenge_id = request.json()['challenge_id']
            with db() as conn:
                conn.execute("UPDATE otp_challenges SET expires_at=now() - interval '1 second' WHERE challenge_id=%s", (challenge_id,))
            response = self.client.post('/api/v1/registration/verify-code', json={'challenge_id': challenge_id, 'code': request.json()['simulated_code']})
        self.assertEqual(response.status_code, 401)

    def test_registration_records_service_consent_after_sms_verification(self):
        with patch('backend.app.SMS_MODE', 'simulated'):
            request = self.client.post('/api/v1/registration/request-code', json={
                'phone_number': self.registration_phone, 'age_band': '18–29', 'governorate': 'TN-11',
                'preferred_language': 'French', 'age_confirmed_18plus': True,
                'service_consent_given': True, 'service_consent_version': 'v3.2',
            })
            self.assertEqual(request.status_code, 200)
            verify = self.client.post('/api/v1/registration/verify-code', json={
                'challenge_id': request.json()['challenge_id'], 'code': request.json()['simulated_code'],
            })
        self.assertEqual(verify.status_code, 201)
        with db() as conn:
            self.assertEqual(conn.execute("SELECT phone_hash FROM identities WHERE user_pid=%s", (verify.json()['user_pid'],)).fetchone()[0], self.registration_hash)
        consents = self.client.get('/api/v1/consents', headers={
            'Authorization': f"Bearer {verify.json()['access_token']}",
        })
        self.assertEqual(consents.status_code, 200)
        self.assertEqual(len(consents.json()), 1)
        self.assertEqual(consents.json()[0]['consent_purpose'], 'Service use')
        self.assertEqual(consents.json()[0]['consent_status'], 'Given')
        self.assertEqual(consents.json()[0]['consent_version'], 'v3.2')
        self.assertEqual(consents.json()[0]['capture_method'], 'In-app')

    def test_totp_code_replay_is_rejected_after_new_login(self):
        fixed_time = 1_700_000_000
        with patch('backend.app.time.time', return_value=fixed_time):
            first_login = self.client.post('/api/v1/staff-auth/login', json={
                'login': 'test.mfa.steward@example.invalid', 'password': 'correct-password',
            })
            self.assertEqual(first_login.status_code, 200)
            code = totp_code(self.totp_secret)
            first_verify = self.client.post('/api/v1/staff-auth/totp/verify',
                headers={'Authorization': f"Bearer {first_login.json()['preauth_token']}"}, json={'code': code})
            self.assertEqual(first_verify.status_code, 200)
            with db() as conn:
                accepted_counter = conn.execute(
                    "SELECT last_totp_counter FROM staff WHERE staff_id=%s", (self.mfa_staff,)
                ).fetchone()[0]
            self.assertEqual(accepted_counter, fixed_time // 30)

            second_login = self.client.post('/api/v1/staff-auth/login', json={
                'login': 'test.mfa.steward@example.invalid', 'password': 'correct-password',
            })
            self.assertEqual(second_login.status_code, 200)
            replay = self.client.post('/api/v1/staff-auth/totp/verify',
                headers={'Authorization': f"Bearer {second_login.json()['preauth_token']}"}, json={'code': code})
        self.assertEqual(replay.status_code, 401)
        with db() as conn:
            self.assertEqual(conn.execute(
                "SELECT last_totp_counter FROM staff WHERE staff_id=%s", (self.mfa_staff,)
            ).fetchone()[0], accepted_counter)

    def test_totp_requires_valid_code_and_does_not_expose_secret(self):
        login = self.client.post('/api/v1/staff-auth/login', json={'login':'test.mfa.steward@example.invalid','password':'correct-password'})
        self.assertEqual(login.status_code, 200)
        preauth = login.json()['preauth_token']
        self.assertNotIn(self.totp_secret, login.text)
        invalid = self.client.post('/api/v1/staff-auth/totp/verify', headers={'Authorization':f'Bearer {preauth}'}, json={'code':'000000'})
        self.assertEqual(invalid.status_code, 401)
        valid = self.client.post('/api/v1/staff-auth/totp/verify', headers={'Authorization':f'Bearer {preauth}'}, json={'code':totp_code(self.totp_secret)})
        self.assertEqual(valid.status_code, 200)
        self.assertIn('access_token', valid.json())
        replay = self.client.post('/api/v1/staff-auth/totp/verify', headers={'Authorization':f'Bearer {preauth}'}, json={'code':totp_code(self.totp_secret)})
        self.assertEqual(replay.status_code, 401)
        with db() as conn:
            encrypted = conn.execute("SELECT totp_secret_encrypted FROM staff WHERE staff_id=%s", (self.mfa_staff,)).fetchone()[0]
        self.assertNotEqual(encrypted, self.totp_secret.encode())

    def test_totp_rejects_after_five_invalid_attempts(self):
        login = self.client.post('/api/v1/staff-auth/login', json={'login':'test.mfa.steward@example.invalid','password':'correct-password'})
        preauth = login.json()['preauth_token']
        for attempt in range(4):
            response = self.client.post('/api/v1/staff-auth/totp/verify', headers={'Authorization':f'Bearer {preauth}'}, json={'code':'000000'})
            self.assertEqual(response.status_code, 401, attempt)
        response = self.client.post('/api/v1/staff-auth/totp/verify', headers={'Authorization':f'Bearer {preauth}'}, json={'code':'000000'})
        self.assertEqual(response.status_code, 429)
        response = self.client.post('/api/v1/staff-auth/totp/verify', headers={'Authorization':f'Bearer {preauth}'}, json={'code':totp_code(self.totp_secret)})
        self.assertEqual(response.status_code, 429)


if __name__ == '__main__':
    unittest.main(verbosity=2)
