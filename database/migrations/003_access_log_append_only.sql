BEGIN;

CREATE OR REPLACE FUNCTION prevent_access_log_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'access_log is append-only' USING ERRCODE = '55000';
END;
$$;

DROP TRIGGER IF EXISTS access_log_no_update ON access_log;
CREATE TRIGGER access_log_no_update
BEFORE UPDATE OR DELETE ON access_log
FOR EACH ROW EXECUTE FUNCTION prevent_access_log_mutation();

COMMIT;
