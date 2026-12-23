BEGIN;

CREATE OR REPLACE FUNCTION execute_deletion_request(p_request_id VARCHAR(7), p_staff_id VARCHAR(10))
RETURNS VOID
LANGUAGE plpgsql
AS $$
DECLARE
    target_user UUID;
    requester_role VARCHAR(20);
BEGIN
    SELECT role INTO requester_role
    FROM staff
    WHERE staff_id = p_staff_id AND active IS TRUE;

    IF requester_role IS DISTINCT FROM 'Data steward' THEN
        RAISE EXCEPTION 'Only an active Data steward can execute deletion';
    END IF;

    SELECT user_pid INTO target_user
    FROM data_requests
    WHERE request_id = p_request_id
      AND record_type = 'Deletion request'
      AND closed_at IS NULL
    FOR UPDATE;

    IF target_user IS NULL THEN
        RAISE EXCEPTION 'Open deletion request not found';
    END IF;

    DELETE FROM users WHERE user_pid = target_user;

    UPDATE data_requests
       SET closed_at = CURRENT_DATE,
           outcome = 'Executed by Data steward; personal data deleted'
     WHERE request_id = p_request_id;
END;
$$;

COMMIT;
