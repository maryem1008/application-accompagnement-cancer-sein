BEGIN;

CREATE TABLE totp_challenges (
    challenge_id VARCHAR(128) PRIMARY KEY,
    staff_id VARCHAR(10) NOT NULL REFERENCES staff(staff_id) ON DELETE CASCADE,
    failed_attempts SMALLINT NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0 AND failed_attempts <= 5),
    expires_at TIMESTAMPTZ NOT NULL,
    verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX totp_challenges_staff_id_idx ON totp_challenges(staff_id);

COMMIT;
