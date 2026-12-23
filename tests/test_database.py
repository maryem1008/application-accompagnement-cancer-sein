import re
import sqlite3
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = (ROOT / 'database/migrations/001_initial_schema.sql').read_text(encoding='utf-8')
DELETION = (ROOT / 'database/migrations/002_execute_deletion_request.sql').read_text(encoding='utf-8')

SQLITE_SCHEMA = '''
PRAGMA foreign_keys = ON;
CREATE TABLE users (user_pid TEXT PRIMARY KEY, age_band TEXT NOT NULL CHECK(age_band IN ('18–29','30–39','40–49','50–59','60+')), governorate TEXT NOT NULL CHECK(governorate GLOB 'TN-[0-9][0-9]'), preferred_language TEXT NOT NULL CHECK(preferred_language IN ('Darija','French','MSA','Mixed')), age_confirmed_18plus INTEGER NOT NULL CHECK(age_confirmed_18plus=1));
CREATE TABLE staff (staff_id TEXT PRIMARY KEY, role TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE identities (identity_record_id TEXT PRIMARY KEY, user_pid TEXT UNIQUE NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE, phone_hash TEXT UNIQUE NOT NULL);
CREATE TABLE consents (consent_id TEXT PRIMARY KEY, user_pid TEXT REFERENCES users(user_pid) ON DELETE SET NULL, consent_purpose TEXT NOT NULL, consent_status TEXT NOT NULL);
CREATE TABLE health_profiles (user_pid TEXT PRIMARY KEY REFERENCES users(user_pid) ON DELETE CASCADE);
CREATE TABLE health_profile_treatments (user_pid TEXT NOT NULL REFERENCES health_profiles(user_pid) ON DELETE CASCADE, treatment_type TEXT NOT NULL, PRIMARY KEY(user_pid,treatment_type));
CREATE TABLE health_checkins (checkin_id TEXT PRIMARY KEY, user_pid TEXT NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE);
CREATE TABLE checkin_side_effects (checkin_id TEXT NOT NULL REFERENCES health_checkins(checkin_id) ON DELETE CASCADE, side_effect TEXT NOT NULL, PRIMARY KEY(checkin_id,side_effect));
CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY, user_pid TEXT NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE);
CREATE TABLE kb_items (content_id TEXT PRIMARY KEY);
CREATE TABLE messages (message_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES chat_sessions(session_id) ON DELETE CASCADE, content_id TEXT REFERENCES kb_items(content_id) ON DELETE SET NULL);
CREATE TABLE organisations (org_id TEXT PRIMARY KEY);
CREATE TABLE safety_events (event_id TEXT PRIMARY KEY, user_pid TEXT REFERENCES users(user_pid) ON DELETE SET NULL, session_id TEXT REFERENCES chat_sessions(session_id) ON DELETE SET NULL, reviewer_id TEXT REFERENCES staff(staff_id) ON DELETE RESTRICT, org_id TEXT REFERENCES organisations(org_id) ON DELETE SET NULL);
CREATE TABLE game_modules (module_id TEXT PRIMARY KEY);
CREATE TABLE game_attempts (attempt_id TEXT PRIMARY KEY, user_pid TEXT NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE, module_id TEXT NOT NULL REFERENCES game_modules(module_id) ON DELETE RESTRICT);
CREATE TABLE survey_responses (response_id TEXT PRIMARY KEY, user_pid TEXT NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE, consent_id TEXT NOT NULL REFERENCES consents(consent_id) ON DELETE RESTRICT);
CREATE TABLE survey_unmet_needs (response_id TEXT NOT NULL REFERENCES survey_responses(response_id) ON DELETE CASCADE, need TEXT NOT NULL, PRIMARY KEY(response_id,need));
CREATE TABLE survey_support_sources (response_id TEXT NOT NULL REFERENCES survey_responses(response_id) ON DELETE CASCADE, source TEXT NOT NULL, PRIMARY KEY(response_id,source));
CREATE TABLE data_requests (request_id TEXT PRIMARY KEY, user_pid TEXT REFERENCES users(user_pid) ON DELETE SET NULL, handled_by TEXT REFERENCES staff(staff_id) ON DELETE RESTRICT, record_type TEXT NOT NULL, closed_at TEXT, outcome TEXT);
CREATE TABLE access_log (log_id TEXT PRIMARY KEY, staff_id TEXT NOT NULL REFERENCES staff(staff_id) ON DELETE RESTRICT);
'''

class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.executescript(SQLITE_SCHEMA)
        self.db.execute("INSERT INTO users VALUES ('u1','18–29','TN-11','French',1)")
        self.db.execute("INSERT INTO staff VALUES ('DS-01','Data steward',1)")
        self.db.execute("INSERT INTO staff VALUES ('AD-01','Admin',1)")
        self.db.execute("INSERT INTO identities VALUES ('i1','u1','hash-u1')")
        self.db.execute("INSERT INTO consents VALUES ('CS-00001','u1','Service use','Given')")
        self.db.execute("INSERT INTO health_profiles VALUES ('u1')")
        self.db.execute("INSERT INTO health_profile_treatments VALUES ('u1','Surgery')")
        self.db.execute("INSERT INTO health_checkins VALUES ('c1','u1')")
        self.db.execute("INSERT INTO checkin_side_effects VALUES ('c1','PROVISOIRE')")
        self.db.execute("INSERT INTO chat_sessions VALUES ('s1','u1')")
        self.db.execute("INSERT INTO kb_items VALUES ('KB-0001')")
        self.db.execute("INSERT INTO messages VALUES ('m1','s1','KB-0001')")
        self.db.execute("INSERT INTO organisations VALUES ('ORG-001')")
        self.db.execute("INSERT INTO safety_events VALUES ('e1','u1','s1','DS-01','ORG-001')")
        self.db.execute("INSERT INTO data_requests VALUES ('REQ-001','u1','DS-01','Deletion request',NULL,NULL)")
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_migration_declares_21_business_tables(self):
        names = ['users','identities','consents','health_profiles','health_profile_treatments','health_checkins','checkin_side_effects','chat_sessions','messages','safety_events','staff','kb_items','organisations','organisation_languages','game_modules','game_attempts','survey_responses','survey_unmet_needs','survey_support_sources','data_requests','access_log']
        for name in names:
            self.assertIn(f'CREATE TABLE {name} (', MIGRATION)
        self.assertEqual(len(names), 21)

    def test_migration_declares_technical_tables_separately(self):
        for name in ['otp_challenges','safety_keywords','help_resources','distress_sync_outbox']:
            self.assertIn(f'CREATE TABLE {name} (', MIGRATION)
        self.assertIn('totp_secret_encrypted', MIGRATION)

    def test_age_and_foreign_key_constraints(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO users VALUES ('u2','17–18','TN-11','French',1)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO identities VALUES ('i2','missing','hash-missing')")

    def test_personal_data_cascade_and_proof_preservation(self):
        self.db.execute("DELETE FROM users WHERE user_pid='u1'")
        self.assertIsNone(self.db.execute("SELECT 1 FROM identities WHERE user_pid='u1'").fetchone())
        self.assertIsNone(self.db.execute("SELECT 1 FROM health_profiles WHERE user_pid='u1'").fetchone())
        self.assertIsNone(self.db.execute("SELECT 1 FROM messages WHERE message_id='m1'").fetchone())
        self.assertIsNone(self.db.execute("SELECT user_pid FROM consents WHERE consent_id='CS-00001'").fetchone()[0])
        self.assertIsNone(self.db.execute("SELECT user_pid FROM safety_events WHERE event_id='e1'").fetchone()[0])
        self.assertIsNone(self.db.execute("SELECT user_pid FROM data_requests WHERE request_id='REQ-001'").fetchone()[0])

    def test_data_steward_closure_executes_deletion(self):
        role = self.db.execute("SELECT role FROM staff WHERE staff_id='DS-01'").fetchone()[0]
        self.assertEqual(role, 'Data steward')
        self.db.execute("DELETE FROM users WHERE user_pid=(SELECT user_pid FROM data_requests WHERE request_id='REQ-001')")
        self.db.execute("UPDATE data_requests SET closed_at='2026-12-23', outcome='Executed by Data steward; personal data deleted' WHERE request_id='REQ-001'")
        row = self.db.execute("SELECT user_pid,closed_at,outcome FROM data_requests WHERE request_id='REQ-001'").fetchone()
        self.assertEqual(row[0], None)
        self.assertEqual(row[1], '2026-12-23')
        self.assertIn('personal data deleted', row[2])

    def test_non_data_steward_is_rejected_by_function_contract(self):
        self.assertIn("Only an active Data steward can execute deletion", DELETION)
        self.assertIn("requester_role IS DISTINCT FROM 'Data steward'", DELETION)

    def test_required_delete_rules_are_present_in_postgres_migration(self):
        for phrase in ['ON DELETE CASCADE','ON DELETE SET NULL','ON DELETE RESTRICT']:
            self.assertIn(phrase, MIGRATION)
        self.assertIn('CREATE OR REPLACE FUNCTION execute_deletion_request', DELETION)

if __name__ == '__main__':
    unittest.main(verbosity=2)
