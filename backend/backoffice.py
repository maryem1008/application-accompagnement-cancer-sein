"""Back-office, part 1: deletion requests (Data steward)."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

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


class EventUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_status: Literal["Open", "In progress", "Resolved", "Closed"]
    action_taken: Literal["Resource shared", "Human contacted", "Referral", "None needed"]
    referral_outcome: Literal["Contacted", "Attended", "Unknown", "N/A", "Declined"] | None = None
    org_id: str | None = Field(default=None, pattern=r"^ORG-[0-9]{3}$")


def _safety_reviewer(staff: dict = Depends(current_staff)) -> dict:
    if staff["role"] != "Safety reviewer":
        raise HTTPException(status_code=403, detail="Safety reviewer role required")
    return staff


@router.get("/safety-events")
def safety_queue(staff: dict = Depends(_safety_reviewer)) -> dict:
    with db() as conn:
        events = conn.execute(
            "SELECT coalesce(json_agg(t),'[]') FROM (SELECT event_id, severity, event_status, action_taken, referral_outcome, "
            "org_id, reviewer_id, to_char(flagged_at,'YYYY-MM-DD HH24:MI') AS flagged, "
            # Resolution delay is computed on read, never stored.
            "floor(extract(epoch FROM resolved_at - flagged_at)/60)::int AS delay_minutes FROM safety_events "
            "ORDER BY (event_status IN ('Resolved','Closed')), "
            "array_position(ARRAY['Critical','High','Medium','Low']::varchar[], severity), flagged_at LIMIT 100) t").fetchone()[0]
        orgs = conn.execute("SELECT org_id, org_name FROM organisations ORDER BY org_name LIMIT 100").fetchall()
    return {"events": events, "organisations": [{"org_id": o[0], "org_name": o[1]} for o in orgs]}


@router.patch("/safety-events/{event_id}")
def update_event(event_id: UUID, body: EventUpdate, staff: dict = Depends(_safety_reviewer)) -> dict:
    done = body.event_status in ("Resolved", "Closed")
    with db() as conn:
        if body.org_id and not conn.execute("SELECT 1 FROM organisations WHERE org_id=%s", (body.org_id,)).fetchone():
            raise HTTPException(status_code=422, detail="Unknown organisation")
        changed = conn.execute(
            "UPDATE safety_events SET event_status=%s, action_taken=%s, referral_outcome=%s, org_id=%s, reviewer_id=%s, "
            "resolved_at = CASE WHEN %s THEN coalesce(resolved_at, greatest(now(), flagged_at)) END WHERE event_id=%s",
            (body.event_status, body.action_taken, body.referral_outcome, body.org_id, staff["staff_id"], done, event_id)).rowcount
    if not changed:
        raise HTTPException(status_code=404, detail="Event not found")
    return {"event_id": str(event_id), "reviewer_id": staff["staff_id"]}
