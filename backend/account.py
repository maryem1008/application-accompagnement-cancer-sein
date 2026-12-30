"""My data: export of the user's own records and deletion request."""
from fastapi import APIRouter, Depends, HTTPException

from backend.app import current_user, db, decrypt_phone_number

router = APIRouter(prefix="/api/v1/me")
EXPORT = {
    "profile": "SELECT * FROM users WHERE user_pid=%s",
    "consents": "SELECT * FROM consents WHERE user_pid=%s",
    "health_profile": "SELECT * FROM health_profiles WHERE user_pid=%s",
    "treatments": "SELECT * FROM health_profile_treatments WHERE user_pid=%s",
    "checkins": "SELECT h.checkin_date, array(SELECT side_effect FROM checkin_side_effects s WHERE s.checkin_id=h.checkin_id) AS side_effects FROM health_checkins h WHERE user_pid=%s",
    "messages": "SELECT m.* FROM messages m JOIN chat_sessions s USING (session_id) WHERE s.user_pid=%s ORDER BY m.message_timestamp",
    "safety_events": "SELECT flagged_at, severity, action_taken, event_status FROM safety_events WHERE user_pid=%s",
    "data_requests": "SELECT request_id, record_type, received_at, closed_at, outcome FROM data_requests WHERE user_pid=%s",
}


@router.get("/export")
def export(user: dict = Depends(current_user)) -> dict:
    pid = user["user_pid"]
    with db() as conn:
        data = {name: conn.execute(f"SELECT coalesce(json_agg(t),'[]') FROM ({sql}) t", (pid,)).fetchone()[0]
                for name, sql in EXPORT.items()}
        phone = conn.execute("SELECT phone_number_encrypted FROM identities WHERE user_pid=%s", (pid,)).fetchone()
    data["phone_number"] = decrypt_phone_number(bytes(phone[0])) if phone else None
    return data


def _latest(conn, pid):
    row = conn.execute(
        "SELECT request_id, received_at, closed_at FROM data_requests WHERE user_pid=%s AND record_type='Deletion request' "
        "ORDER BY (closed_at IS NULL) DESC, received_at DESC, request_id DESC LIMIT 1", (pid,)).fetchone()
    return {"request_id": row[0], "received_at": row[1], "status": "Closed" if row[2] else "Open"} if row else {"status": "None"}


@router.get("/deletion")
def deletion_status(user: dict = Depends(current_user)) -> dict:
    with db() as conn:
        return _latest(conn, user["user_pid"])


@router.post("/deletion", status_code=201)
def request_deletion(user: dict = Depends(current_user)) -> dict:
    pid = user["user_pid"]
    with db() as conn:
        conn.execute("LOCK TABLE data_requests IN EXCLUSIVE MODE")  # one request and one number at a time
        current = _latest(conn, pid)
        if current["status"] == "Open":
            return current
        free = conn.execute(
            "SELECT 'REQ-' || lpad(n::text,3,'0') FROM generate_series(1,999) n WHERE NOT EXISTS "
            "(SELECT 1 FROM data_requests WHERE request_id='REQ-' || lpad(n::text,3,'0')) ORDER BY n LIMIT 1").fetchone()
        if not free:
            raise HTTPException(status_code=503, detail="No request number available")
        conn.execute("INSERT INTO data_requests (request_id,user_pid,record_type,received_at) VALUES (%s,%s,'Deletion request',CURRENT_DATE)", (free[0], pid))
        return _latest(conn, pid)
