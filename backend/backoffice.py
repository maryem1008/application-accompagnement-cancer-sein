"""Back-office, part 1: deletion requests (Data steward)."""
from fastapi import APIRouter, Depends, HTTPException

from backend.app import current_staff, db

router = APIRouter(prefix="/api/v1/backoffice")


@router.get("/deletion-requests")
def open_deletion_requests(staff: dict = Depends(current_staff)) -> list[dict]:
    if staff["role"] != "Data steward":
        raise HTTPException(status_code=403, detail="Data steward role required")
    with db() as conn:
        rows = conn.execute(
            "SELECT request_id, received_at FROM data_requests WHERE record_type='Deletion request' "
            "AND closed_at IS NULL AND user_pid IS NOT NULL ORDER BY received_at, request_id").fetchall()
    return [{"request_id": r[0], "received_at": r[1]} for r in rows]
