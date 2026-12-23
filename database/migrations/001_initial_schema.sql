BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
    user_pid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    age_band VARCHAR(10) NOT NULL CHECK (age_band IN ('18–29','30–39','40–49','50–59','60+')),
    governorate CHAR(5) NOT NULL CHECK (governorate ~ '^TN-[0-9]{2}$'),
    preferred_language VARCHAR(10) NOT NULL CHECK (preferred_language IN ('Darija','French','MSA','Mixed')),
    access_channel VARCHAR(10) NOT NULL DEFAULT 'App' CHECK (access_channel IN ('App','Web','WhatsApp','Voice')),
    registration_date DATE NOT NULL DEFAULT CURRENT_DATE,
    last_active_date DATE NOT NULL DEFAULT CURRENT_DATE,
    age_confirmed_18plus BOOLEAN NOT NULL DEFAULT TRUE CHECK (age_confirmed_18plus IS TRUE),
    CHECK (last_active_date >= registration_date)
);

CREATE TABLE identities (
    identity_record_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_pid UUID NOT NULL UNIQUE REFERENCES users(user_pid) ON DELETE CASCADE,
    phone_number_encrypted BYTEA NOT NULL,
    phone_hash CHAR(64) NOT NULL UNIQUE,
    display_name_encrypted BYTEA,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE consents (
    consent_id VARCHAR(8) PRIMARY KEY CHECK (consent_id ~ '^CS-[0-9]{5}$'),
    user_pid UUID REFERENCES users(user_pid) ON DELETE SET NULL,
    consent_purpose VARCHAR(25) NOT NULL CHECK (consent_purpose IN ('Service use','Health data','Research interview','Survey','Usability test','Recording')),
    consent_version VARCHAR(10) NOT NULL CHECK (consent_version ~ '^v[0-9]+\.[0-9]+$'),
    consent_status VARCHAR(10) NOT NULL CHECK (consent_status IN ('Given','Withdrawn','Expired')),
    given_at TIMESTAMPTZ NOT NULL,
    withdrawn_at TIMESTAMPTZ,
    capture_method VARCHAR(20) NOT NULL CHECK (capture_method IN ('In-app','Written form','Recorded verbal')),
    CHECK (withdrawn_at IS NULL OR withdrawn_at >= given_at),
    CHECK ((consent_status = 'Withdrawn') = (withdrawn_at IS NOT NULL))
);

CREATE TABLE health_profiles (
    user_pid UUID PRIMARY KEY REFERENCES users(user_pid) ON DELETE CASCADE,
    cancer_type VARCHAR(25) NOT NULL CHECK (cancer_type IN ('Breast','Cervical','Other','Prefer not to say')),
    care_phase VARCHAR(30) NOT NULL DEFAULT 'PROVISOIRE',
    diagnosis_period_band VARCHAR(10) NOT NULL CHECK (diagnosis_period_band IN ('<1 yr','1–2 yrs','3–5 yrs','>5 yrs','Prefer not to say')),
    diagnosis_year SMALLINT CHECK (diagnosis_year BETWEEN 1950 AND EXTRACT(YEAR FROM CURRENT_DATE)),
    facility_type VARCHAR(20) NOT NULL CHECK (facility_type IN ('Public hospital','Private clinic','Abroad','Prefer not to say')),
    fertility_info_interest BOOLEAN,
    health_consent_version VARCHAR(10) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE health_profile_treatments (
    user_pid UUID NOT NULL REFERENCES health_profiles(user_pid) ON DELETE CASCADE,
    treatment_type VARCHAR(25) NOT NULL CHECK (treatment_type IN ('Surgery','Reconstruction','Chemotherapy','Radiotherapy','Hormone therapy','Targeted therapy','Immunotherapy','Prefer not to say')),
    PRIMARY KEY (user_pid, treatment_type)
);

CREATE TABLE health_checkins (
    checkin_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_pid UUID NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE,
    checkin_date DATE NOT NULL
);

CREATE TABLE checkin_side_effects (
    checkin_id UUID NOT NULL REFERENCES health_checkins(checkin_id) ON DELETE CASCADE,
    side_effect VARCHAR(25) NOT NULL DEFAULT 'PROVISOIRE',
    PRIMARY KEY (checkin_id, side_effect)
);

CREATE TABLE chat_sessions (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_pid UUID NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE,
    channel VARCHAR(10) NOT NULL CHECK (channel IN ('App','Web','WhatsApp','Voice')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ,
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);

CREATE TABLE staff (
    staff_id VARCHAR(10) PRIMARY KEY CHECK (staff_id ~ '^[A-Z]{2,3}-[0-9]{2}$'),
    login VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('Data steward','Clinical reviewer','Safety reviewer','Content team','Admin')),
    totp_secret_encrypted BYTEA,
    mfa_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE kb_items (
    content_id VARCHAR(7) PRIMARY KEY CHECK (content_id ~ '^KB-[0-9]{4}$'),
    clinical_reviewer VARCHAR(10) REFERENCES staff(staff_id) ON DELETE RESTRICT,
    superseded_by VARCHAR(7) REFERENCES kb_items(content_id) ON DELETE SET NULL,
    title VARCHAR(200) NOT NULL,
    topic VARCHAR(50) NOT NULL DEFAULT 'PROVISOIRE',
    content_text TEXT NOT NULL,
    language VARCHAR(10) NOT NULL CHECK (language IN ('Darija','French','MSA')),
    source_type VARCHAR(25) NOT NULL DEFAULT 'PROVISOIRE',
    source_reference TEXT NOT NULL,
    evidence_level VARCHAR(20) CHECK (evidence_level IN ('High','Moderate','Low','Expert opinion')),
    local_applicability VARCHAR(20) CHECK (local_applicability IN ('Applies','Needs adaptation','Not applicable')),
    content_version VARCHAR(10) NOT NULL CHECK (content_version ~ '^v[0-9]+\.[0-9]+$'),
    approval_status VARCHAR(20) NOT NULL DEFAULT 'Draft' CHECK (approval_status IN ('Draft','Clinically approved','Retired')),
    review_date DATE,
    expiry_date DATE,
    is_fictional BOOLEAN NOT NULL DEFAULT TRUE,
    CHECK (expiry_date IS NULL OR review_date IS NULL OR expiry_date > review_date),
    CHECK (approval_status <> 'Clinically approved' OR review_date IS NOT NULL)
);

CREATE TABLE organisations (
    org_id VARCHAR(7) PRIMARY KEY CHECK (org_id ~ '^ORG-[0-9]{3}$'),
    org_name VARCHAR(200) NOT NULL,
    service_type VARCHAR(30) NOT NULL DEFAULT 'PROVISOIRE',
    governorate CHAR(5) NOT NULL CHECK (governorate ~ '^TN-[0-9]{2}$'),
    contact_phone VARCHAR(20) NOT NULL,
    address TEXT,
    cost VARCHAR(20) CHECK (cost IN ('Free','Covered by CNAM','Paid','Unknown')),
    verified_date DATE NOT NULL,
    verification_method VARCHAR(25) CHECK (verification_method IN ('Phone call','Site visit','Partner confirmation'))
);

CREATE TABLE organisation_languages (
    org_id VARCHAR(7) NOT NULL REFERENCES organisations(org_id) ON DELETE CASCADE,
    language VARCHAR(10) NOT NULL CHECK (language IN ('Darija','French','MSA')),
    PRIMARY KEY (org_id, language)
);

CREATE TABLE game_modules (
    module_id VARCHAR(5) PRIMARY KEY CHECK (module_id ~ '^GM-[0-9]{2}$'),
    title VARCHAR(200) NOT NULL,
    topic VARCHAR(50) NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE game_attempts (
    attempt_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_pid UUID NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE,
    module_id VARCHAR(5) NOT NULL REFERENCES game_modules(module_id) ON DELETE RESTRICT,
    attempt_number SMALLINT NOT NULL CHECK (attempt_number >= 1),
    pre_score SMALLINT CHECK (pre_score BETWEEN 0 AND 100),
    quiz_score SMALLINT CHECK (quiz_score BETWEEN 0 AND 100),
    completion_status VARCHAR(10) NOT NULL CHECK (completion_status IN ('Started','Completed')),
    completed_at TIMESTAMPTZ,
    UNIQUE (user_pid, module_id, attempt_number),
    CHECK (completion_status = 'Started' OR completed_at IS NOT NULL)
);

CREATE TABLE survey_responses (
    response_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_pid UUID NOT NULL REFERENCES users(user_pid) ON DELETE CASCADE,
    consent_id VARCHAR(8) NOT NULL REFERENCES consents(consent_id) ON DELETE RESTRICT,
    survey_wave VARCHAR(5) NOT NULL CHECK (survey_wave ~ '^W[0-9]+$'),
    survey_date DATE NOT NULL,
    time_since_diag VARCHAR(10) CHECK (time_since_diag IN ('<1 yr','1–2 yrs','3–5 yrs','>5 yrs')),
    quality_of_life_score NUMERIC(5,2),
    chifaa_satisfaction SMALLINT CHECK (chifaa_satisfaction BETWEEN 1 AND 5),
    open_comments TEXT
);

CREATE TABLE survey_unmet_needs (
    response_id UUID NOT NULL REFERENCES survey_responses(response_id) ON DELETE CASCADE,
    need VARCHAR(15) NOT NULL CHECK (need IN ('Information','Emotional','Financial','Legal','Fertility','Practical','Other')),
    PRIMARY KEY (response_id, need)
);

CREATE TABLE survey_support_sources (
    response_id UUID NOT NULL REFERENCES survey_responses(response_id) ON DELETE CASCADE,
    source VARCHAR(15) NOT NULL CHECK (source IN ('Family','Peers','Association','Clinician','Online','CHIFAA')),
    PRIMARY KEY (response_id, source)
);

CREATE TABLE data_requests (
    request_id VARCHAR(7) PRIMARY KEY CHECK (request_id ~ '^REQ-[0-9]{3}$'),
    user_pid UUID REFERENCES users(user_pid) ON DELETE SET NULL,
    handled_by VARCHAR(10) REFERENCES staff(staff_id) ON DELETE RESTRICT,
    record_type VARCHAR(25) NOT NULL CHECK (record_type IN ('Access request','Rectification','Deletion request','Consent withdrawal','Incident / breach')),
    received_at DATE NOT NULL,
    closed_at DATE,
    outcome TEXT,
    inpdp_notified BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (closed_at IS NULL OR closed_at >= received_at)
);

CREATE TABLE access_log (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    staff_id VARCHAR(10) NOT NULL REFERENCES staff(staff_id) ON DELETE RESTRICT,
    table_name VARCHAR(50) NOT NULL,
    record_ref VARCHAR(50) NOT NULL,
    action VARCHAR(10) NOT NULL CHECK (action IN ('Read','Export','Edit','Delete')),
    purpose VARCHAR(20) NOT NULL CHECK (purpose IN ('Safety follow-up','Support','Analysis','Maintenance','Audit','Other')),
    accessed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE messages (
    message_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES chat_sessions(session_id) ON DELETE CASCADE,
    content_id VARCHAR(7) REFERENCES kb_items(content_id) ON DELETE SET NULL,
    sender_role VARCHAR(15) NOT NULL CHECK (sender_role IN ('User','AI','Human reviewer')),
    message_timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
    message_text TEXT NOT NULL,
    detected_language VARCHAR(10) CHECK (detected_language IN ('Darija','French','MSA','Mixed')),
    topic_tag VARCHAR(50),
    distress_flag BOOLEAN NOT NULL DEFAULT FALSE,
    rephrase_flag BOOLEAN NOT NULL DEFAULT FALSE,
    error_flag BOOLEAN NOT NULL DEFAULT FALSE,
    response_latency_ms INTEGER CHECK (response_latency_ms >= 0),
    kb_version VARCHAR(12),
    user_feedback SMALLINT CHECK (user_feedback BETWEEN 1 AND 5)
);

CREATE TABLE safety_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_pid UUID REFERENCES users(user_pid) ON DELETE SET NULL,
    session_id UUID REFERENCES chat_sessions(session_id) ON DELETE SET NULL,
    reviewer_id VARCHAR(10) REFERENCES staff(staff_id) ON DELETE RESTRICT,
    org_id VARCHAR(7) REFERENCES organisations(org_id) ON DELETE SET NULL,
    trigger_type VARCHAR(30) NOT NULL DEFAULT 'PROVISOIRE',
    severity VARCHAR(10) NOT NULL CHECK (severity IN ('Low','Medium','High','Critical')),
    action_taken VARCHAR(20) NOT NULL CHECK (action_taken IN ('Resource shared','Human contacted','Referral','None needed')),
    event_status VARCHAR(12) NOT NULL DEFAULT 'Open' CHECK (event_status IN ('Open','In progress','Resolved','Closed')),
    flagged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    referral_outcome VARCHAR(10) CHECK (referral_outcome IN ('Contacted','Attended','Unknown','N/A','Declined')),
    CHECK (resolved_at IS NULL OR resolved_at >= flagged_at)
);

-- Tables techniques : elles ne font pas partie des 21 tables métier.
CREATE TABLE otp_challenges (
    challenge_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone_hash CHAR(64) NOT NULL,
    code_hash CHAR(64) NOT NULL,
    mode VARCHAR(12) NOT NULL CHECK (mode IN ('demo','simulated')),
    expires_at TIMESTAMPTZ NOT NULL,
    attempts SMALLINT NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    consumed_at TIMESTAMPTZ
);

CREATE TABLE safety_keywords (
    keyword_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    language VARCHAR(10) NOT NULL CHECK (language IN ('Darija','French','MSA','Mixed')),
    keyword_normalized TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    version VARCHAR(10) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (language, keyword_normalized)
);

CREATE TABLE help_resources (
    resource_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    language VARCHAR(10) NOT NULL CHECK (language IN ('Darija','French','MSA','Mixed')),
    label TEXT NOT NULL,
    phone_or_uri TEXT NOT NULL,
    resource_type VARCHAR(20) NOT NULL CHECK (resource_type IN ('Phone','Web','Organization','PROVISIONAL')),
    is_fictional BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    version VARCHAR(10) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE distress_sync_outbox (
    outbox_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    local_event_id UUID NOT NULL UNIQUE,
    payload_encrypted BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts SMALLINT NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    synced_at TIMESTAMPTZ
);

COMMIT;
