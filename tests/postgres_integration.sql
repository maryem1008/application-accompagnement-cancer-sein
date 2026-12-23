\set ON_ERROR_STOP on
BEGIN;

DO $$
BEGIN
    BEGIN
        INSERT INTO users (user_pid, age_band, governorate, preferred_language, age_confirmed_18plus)
        VALUES ('00000000-0000-0000-0000-000000000001', '17–18', 'TN-11', 'French', TRUE);
        RAISE EXCEPTION 'CHECK age_band was not enforced';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'PASS check_age_band';
    END;
END $$;

DO $$
BEGIN
    BEGIN
        INSERT INTO identities (user_pid, phone_number_encrypted, phone_hash)
        VALUES ('00000000-0000-0000-0000-000000000099', decode('00','hex'), repeat('f',64));
        RAISE EXCEPTION 'FK identities.user_pid was not enforced';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'PASS fk_identity_user';
    END;
END $$;

DO $$
DECLARE
    reviewer_role TEXT;
BEGIN
    SELECT role INTO reviewer_role FROM staff WHERE staff_id = 'CR-01';
    IF reviewer_role <> 'Clinical reviewer' THEN
        RAISE EXCEPTION 'Clinical reviewer fixture missing';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu USING (constraint_name, table_schema, table_name)
        WHERE tc.table_schema = 'public'
          AND tc.table_name = 'kb_items'
          AND tc.constraint_type = 'FOREIGN KEY'
          AND kcu.column_name = 'clinical_reviewer'
    ) THEN
        RAISE EXCEPTION 'STAFF -> KB_ITEMS clinical_reviewer FK missing';
    END IF;
    RAISE NOTICE 'PASS staff_relit_kb_items clinical_reviewer -> staff.staff_id';
END $$;

DO $$
BEGIN
    BEGIN
        DELETE FROM staff WHERE staff_id = 'CR-01';
        RAISE EXCEPTION 'RESTRICT on kb_items.clinical_reviewer was not enforced';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'PASS staff_restrict_when_referenced_by_kb_items';
    END;
END $$;

INSERT INTO users (user_pid, age_band, governorate, preferred_language, age_confirmed_18plus)
VALUES ('00000000-0000-0000-0000-000000000002', '30–39', 'TN-11', 'French', TRUE);
INSERT INTO identities (user_pid, phone_number_encrypted, phone_hash)
VALUES ('00000000-0000-0000-0000-000000000002', decode('00','hex'), repeat('a',64));
INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method)
VALUES ('CS-99999','00000000-0000-0000-0000-000000000002','Service use','v1.0','Given',now(),'In-app');
INSERT INTO health_profiles (user_pid,cancer_type,care_phase,diagnosis_period_band,facility_type,health_consent_version)
VALUES ('00000000-0000-0000-0000-000000000002','Breast','PROVISOIRE','<1 yr','Public hospital','v1.0');
INSERT INTO data_requests (request_id,user_pid,handled_by,record_type,received_at)
VALUES ('REQ-999','00000000-0000-0000-0000-000000000002','DS-01','Deletion request',CURRENT_DATE);

SELECT execute_deletion_request('REQ-999','DS-01');

DO $$
DECLARE
    deleted_count INTEGER;
    preserved_user UUID;
    closed_date DATE;
BEGIN
    SELECT count(*) INTO deleted_count FROM users WHERE user_pid = '00000000-0000-0000-0000-000000000002';
    IF deleted_count <> 0 THEN RAISE EXCEPTION 'user was not deleted'; END IF;
    SELECT user_pid, closed_at INTO preserved_user, closed_date FROM data_requests WHERE request_id = 'REQ-999';
    IF preserved_user IS NOT NULL OR closed_date IS NULL THEN RAISE EXCEPTION 'deletion proof was not preserved correctly'; END IF;
    IF NOT EXISTS (SELECT 1 FROM consents WHERE consent_id = 'CS-99999' AND user_pid IS NULL) THEN RAISE EXCEPTION 'consent proof was not anonymized'; END IF;
    RAISE NOTICE 'PASS data_steward_deletion_cascade_and_proofs';
END $$;

DO $$
BEGIN
    BEGIN
        PERFORM execute_deletion_request('REQ-999','AD-01');
        RAISE EXCEPTION 'non Data steward was allowed to execute deletion';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM NOT LIKE '%Only an active Data steward%' THEN RAISE; END IF;
        RAISE NOTICE 'PASS non_data_steward_rejected';
    END;
END $$;

INSERT INTO access_log (staff_id,table_name,record_ref,action,purpose)
VALUES ('DS-01','data_requests','REQ-999','Read','Audit');

DO $$
DECLARE
    caught BOOLEAN;
BEGIN
    caught := FALSE;
    BEGIN
        UPDATE access_log SET purpose = 'Other' WHERE record_ref = 'REQ-999';
    EXCEPTION WHEN SQLSTATE '55000' THEN
        caught := TRUE;
    END;
    IF NOT caught THEN RAISE EXCEPTION 'access_log update was allowed'; END IF;
    RAISE NOTICE 'PASS access_log_update_rejected';

    caught := FALSE;
    BEGIN
        DELETE FROM access_log WHERE record_ref = 'REQ-999';
    EXCEPTION WHEN SQLSTATE '55000' THEN
        caught := TRUE;
    END;
    IF NOT caught THEN RAISE EXCEPTION 'access_log delete was allowed'; END IF;
    RAISE NOTICE 'PASS access_log_delete_rejected';
END $$;

INSERT INTO users (user_pid, age_band, governorate, preferred_language, age_confirmed_18plus)
VALUES ('00000000-0000-0000-0000-000000000003', '40–49', 'TN-11', 'Darija', TRUE);
INSERT INTO identities (user_pid, phone_number_encrypted, phone_hash)
VALUES ('00000000-0000-0000-0000-000000000003', decode('00','hex'), repeat('b',64));
INSERT INTO consents (consent_id,user_pid,consent_purpose,consent_version,consent_status,given_at,capture_method)
VALUES ('CS-99998','00000000-0000-0000-0000-000000000003','Service use','v1.0','Given',now(),'In-app'),
       ('CS-99997','00000000-0000-0000-0000-000000000003','Health data','v1.0','Given',now(),'In-app'),
       ('CS-99996','00000000-0000-0000-0000-000000000003','Survey','v1.0','Given',now(),'In-app');
INSERT INTO health_profiles (user_pid,cancer_type,care_phase,diagnosis_period_band,facility_type,health_consent_version)
VALUES ('00000000-0000-0000-0000-000000000003','Breast','PROVISOIRE','1–2 yrs','Public hospital','v1.0');
INSERT INTO health_profile_treatments (user_pid,treatment_type)
VALUES ('00000000-0000-0000-0000-000000000003','Surgery');
INSERT INTO health_checkins (checkin_id,user_pid,checkin_date)
VALUES ('00000000-0000-0000-0000-000000000013','00000000-0000-0000-0000-000000000003',CURRENT_DATE);
INSERT INTO checkin_side_effects (checkin_id,side_effect)
VALUES ('00000000-0000-0000-0000-000000000013','PROVISOIRE');
INSERT INTO chat_sessions (session_id,user_pid,channel)
VALUES ('00000000-0000-0000-0000-000000000023','00000000-0000-0000-0000-000000000003','App');
INSERT INTO messages (message_id,session_id,sender_role,message_text,detected_language)
VALUES ('00000000-0000-0000-0000-000000000033','00000000-0000-0000-0000-000000000023','User','Message fictif de test','Darija');
INSERT INTO safety_events (event_id,user_pid,session_id,reviewer_id,trigger_type,severity,action_taken)
VALUES ('00000000-0000-0000-0000-000000000043','00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000023','SR-01','PROVISOIRE','High','Resource shared');
INSERT INTO game_attempts (attempt_id,user_pid,module_id,attempt_number,pre_score,quiz_score,completion_status,completed_at)
VALUES ('00000000-0000-0000-0000-000000000053','00000000-0000-0000-0000-000000000003','GM-01',1,20,80,'Completed',now());
INSERT INTO survey_responses (response_id,user_pid,consent_id,survey_wave,survey_date,chifaa_satisfaction)
VALUES ('00000000-0000-0000-0000-000000000063','00000000-0000-0000-0000-000000000003','CS-99996','W1',CURRENT_DATE,4);
INSERT INTO survey_unmet_needs (response_id,need)
VALUES ('00000000-0000-0000-0000-000000000063','Information');
INSERT INTO survey_support_sources (response_id,source)
VALUES ('00000000-0000-0000-0000-000000000063','Family');
INSERT INTO data_requests (request_id,user_pid,handled_by,record_type,received_at)
VALUES ('REQ-998','00000000-0000-0000-0000-000000000003','DS-01','Deletion request',CURRENT_DATE);

SELECT execute_deletion_request('REQ-998','DS-01');

DO $$
DECLARE
    remaining INTEGER;
    preserved INTEGER;
BEGIN
    SELECT count(*) INTO remaining FROM users WHERE user_pid = '00000000-0000-0000-0000-000000000003';
    IF remaining <> 0 THEN RAISE EXCEPTION 'complete user was not deleted'; END IF;
    SELECT count(*) INTO remaining FROM identities WHERE user_pid = '00000000-0000-0000-0000-000000000003';
    IF remaining <> 0 THEN RAISE EXCEPTION 'identity was not cascaded'; END IF;
    SELECT count(*) INTO remaining FROM health_profiles WHERE user_pid = '00000000-0000-0000-0000-000000000003';
    IF remaining <> 0 THEN RAISE EXCEPTION 'health profile was not cascaded'; END IF;
    SELECT count(*) INTO remaining FROM health_checkins WHERE user_pid = '00000000-0000-0000-0000-000000000003';
    IF remaining <> 0 THEN RAISE EXCEPTION 'health checkin was not cascaded'; END IF;
    SELECT count(*) INTO remaining FROM chat_sessions WHERE user_pid = '00000000-0000-0000-0000-000000000003';
    IF remaining <> 0 THEN RAISE EXCEPTION 'chat session was not cascaded'; END IF;
    SELECT count(*) INTO remaining FROM game_attempts WHERE user_pid = '00000000-0000-0000-0000-000000000003';
    IF remaining <> 0 THEN RAISE EXCEPTION 'game attempt was not cascaded'; END IF;
    SELECT count(*) INTO remaining FROM survey_responses WHERE user_pid = '00000000-0000-0000-0000-000000000003';
    IF remaining <> 0 THEN RAISE EXCEPTION 'survey response was not cascaded'; END IF;
    SELECT count(*) INTO preserved FROM safety_events WHERE event_id = '00000000-0000-0000-0000-000000000043' AND user_pid IS NULL AND session_id IS NULL;
    IF preserved <> 1 THEN RAISE EXCEPTION 'safety event proof was not preserved'; END IF;
    SELECT count(*) INTO preserved FROM consents WHERE consent_id IN ('CS-99998','CS-99997','CS-99996') AND user_pid IS NULL;
    IF preserved <> 3 THEN RAISE EXCEPTION 'consent proofs were not preserved'; END IF;
    RAISE NOTICE 'PASS complete_user_deletion_health_checkin_chat_safety_game_survey';
END $$;

ROLLBACK;
