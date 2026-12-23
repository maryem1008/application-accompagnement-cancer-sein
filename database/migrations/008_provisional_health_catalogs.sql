BEGIN;

ALTER TABLE health_profiles
    ADD CONSTRAINT health_profiles_care_phase_provisional_catalog
    CHECK (care_phase IN (
        'PROVISOIRE',
        'Diagnosis (PROVISOIRE)',
        'Active treatment (PROVISOIRE)',
        'Post-treatment (PROVISOIRE)',
        'Follow-up (PROVISOIRE)',
        'Remission (PROVISOIRE)',
        'Recurrence (PROVISOIRE)',
        'Palliative care (PROVISOIRE)'
    ));

COMMENT ON CONSTRAINT health_profiles_care_phase_provisional_catalog ON health_profiles
    IS 'Catalogue provisoire à remplacer par les valeurs validées du référentiel AT-007.';

ALTER TABLE checkin_side_effects
    ALTER COLUMN side_effect TYPE VARCHAR(40);

ALTER TABLE checkin_side_effects
    ADD CONSTRAINT checkin_side_effects_provisional_catalog
    CHECK (side_effect IN (
        'PROVISOIRE',
        'Fatigue (PROVISOIRE)',
        'Pain (PROVISOIRE)',
        'Nausea (PROVISOIRE)',
        'Vomiting (PROVISOIRE)',
        'Appetite loss (PROVISOIRE)',
        'Insomnia (PROVISOIRE)',
        'Hot flashes (PROVISOIRE)',
        'Hair loss (PROVISOIRE)',
        'Lymphedema (PROVISOIRE)',
        'Neuropathy (PROVISOIRE)',
        'Mood changes (PROVISOIRE)'
    ));

COMMENT ON CONSTRAINT checkin_side_effects_provisional_catalog ON checkin_side_effects
    IS 'Catalogue provisoire à remplacer par les valeurs validées du référentiel AT-073.';

COMMIT;
