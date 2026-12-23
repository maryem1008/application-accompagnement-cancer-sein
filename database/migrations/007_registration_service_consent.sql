BEGIN;

ALTER TABLE registration_challenges
    ADD COLUMN service_consent_version VARCHAR(10);

ALTER TABLE registration_challenges
    ADD CONSTRAINT registration_service_consent_version_format
    CHECK (service_consent_version IS NULL OR service_consent_version ~ '^v[0-9]+\.[0-9]+$');

COMMIT;
