BEGIN;

CREATE TABLE registration_challenges (
    challenge_id UUID PRIMARY KEY REFERENCES otp_challenges(challenge_id) ON DELETE CASCADE,
    phone_number_encrypted BYTEA NOT NULL,
    age_band VARCHAR(10) NOT NULL CHECK (age_band IN ('18–29','30–39','40–49','50–59','60+')),
    governorate CHAR(5) NOT NULL CHECK (governorate ~ '^TN-[0-9]{2}$'),
    preferred_language VARCHAR(10) NOT NULL CHECK (preferred_language IN ('Darija','French','MSA','Mixed'))
);

COMMIT;
