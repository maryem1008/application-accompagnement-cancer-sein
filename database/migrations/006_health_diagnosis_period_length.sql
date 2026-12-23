BEGIN;

ALTER TABLE health_profiles
    ALTER COLUMN diagnosis_period_band TYPE VARCHAR(25);

COMMIT;
