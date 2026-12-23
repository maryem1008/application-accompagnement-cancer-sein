BEGIN;

ALTER TABLE staff
    ADD COLUMN last_totp_counter BIGINT,
    ADD CONSTRAINT staff_last_totp_counter_nonnegative
        CHECK (last_totp_counter IS NULL OR last_totp_counter >= 0);

COMMIT;
