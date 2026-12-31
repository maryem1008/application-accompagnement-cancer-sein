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


def _role(*roles):
    def check(staff: dict = Depends(current_staff)) -> dict:
        if staff["role"] not in roles:
            raise HTTPException(status_code=403, detail="Role not allowed")
        return staff
    return check


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    topic: str = Field(min_length=1, max_length=50)
    content_text: str = Field(min_length=1, max_length=5000)
    language: Literal["Darija", "French", "MSA"]
    source_reference: str = Field(min_length=1, max_length=500)
    replaces: str | None = Field(default=None, pattern=r"^KB-[0-9]{4}$")


class Decision(BaseModel):
    approve: bool


class Organisation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    org_name: str = Field(min_length=1, max_length=200)
    service_type: str = Field(min_length=1, max_length=30)
    governorate: str = Field(pattern=r"^TN-[0-9]{2}$")
    contact_phone: str = Field(pattern=r"^[+0-9 ]{8,20}$")
    verification_method: Literal["Phone call", "Site visit", "Partner confirmation"]


def _next_id(conn, table, column, prefix, width):
    conn.execute(f"LOCK TABLE {table} IN EXCLUSIVE MODE")
    number = conn.execute(f"SELECT coalesce(max(right({column},{width})::int),0)+1 FROM {table}").fetchone()[0]
    if number >= 10 ** width:
        raise HTTPException(status_code=503, detail="No identifier available")
    return f"{prefix}-{number:0{width}d}"


def _rows(conn, sql):
    return conn.execute(f"SELECT coalesce(json_agg(t),'[]') FROM ({sql}) t").fetchone()[0]


@router.get("/content")
def list_content(staff: dict = Depends(_role("Content team", "Clinical reviewer"))) -> list[dict]:
    with db() as conn:
        return _rows(conn, "SELECT content_id,title,topic,content_text,language,source_reference,content_version,"
                           "approval_status,clinical_reviewer,review_date,expiry_date FROM kb_items "
                           "ORDER BY (approval_status<>'Draft'), content_id DESC")


@router.post("/content", status_code=201)
def create_draft(body: Draft, staff: dict = Depends(_role("Content team"))) -> dict:
    with db() as conn:
        new_id, version = _next_id(conn, "kb_items", "content_id", "KB", 4), "v1.0"
        if body.replaces:
            old = conn.execute("SELECT content_version FROM kb_items WHERE content_id=%s", (body.replaces,)).fetchone()
            if not old:
                raise HTTPException(status_code=404, detail="Card not found")
            major, minor = old[0][1:].split(".")
            version = f"v{major}.{int(minor) + 1}"
        conn.execute("INSERT INTO kb_items (content_id,title,topic,content_text,language,source_reference,content_version) "
                     "VALUES (%s,%s,%s,%s,%s,%s,%s)", (new_id, body.title, body.topic, body.content_text,
                                                        body.language, body.source_reference, version))
        if body.replaces:
            conn.execute("UPDATE kb_items SET superseded_by=%s WHERE content_id=%s", (new_id, body.replaces))
    return {"content_id": new_id, "content_version": version}


@router.post("/content/{content_id}/decision")
def decide(content_id: str, body: Decision, staff: dict = Depends(_role("Clinical reviewer"))) -> dict:
    with db() as conn:
        if body.approve:
            done = conn.execute(
                "UPDATE kb_items SET approval_status='Clinically approved', clinical_reviewer=%s, review_date=CURRENT_DATE, "
                "expiry_date=CURRENT_DATE+365 WHERE content_id=%s AND approval_status='Draft'", (staff["staff_id"], content_id)).rowcount
            if done:  # the previous version leaves the library only once the new one is approved
                conn.execute("UPDATE kb_items SET approval_status='Retired' WHERE superseded_by=%s", (content_id,))
        else:
            done = conn.execute(
                "UPDATE kb_items SET approval_status='Retired', clinical_reviewer=%s, review_date=coalesce(review_date,CURRENT_DATE) "
                "WHERE content_id=%s AND approval_status<>'Retired'", (staff["staff_id"], content_id)).rowcount
    if not done:
        raise HTTPException(status_code=409, detail="Card missing or already processed")
    return {"content_id": content_id}


@router.get("/organisations")
def list_organisations(staff: dict = Depends(_role("Content team"))) -> list[dict]:
    with db() as conn:
        return _rows(conn, "SELECT org_id,org_name,service_type,governorate,contact_phone,verification_method,verified_date,"
                           "verified_date < CURRENT_DATE - INTERVAL '12 months' AS stale FROM organisations "
                           "ORDER BY stale DESC, org_name")


@router.post("/organisations", status_code=201)
def add_organisation(body: Organisation, staff: dict = Depends(_role("Content team"))) -> dict:
    with db() as conn:
        org_id = _next_id(conn, "organisations", "org_id", "ORG", 3)
        conn.execute("INSERT INTO organisations (org_id,org_name,service_type,governorate,contact_phone,verification_method,verified_date) "
                     "VALUES (%s,%s,%s,%s,%s,%s,CURRENT_DATE)", (org_id, *body.model_dump().values()))
    return {"org_id": org_id}


@router.put("/organisations/{org_id}")
def verify_organisation(org_id: str, body: Organisation, staff: dict = Depends(_role("Content team"))) -> dict:
    with db() as conn:
        done = conn.execute("UPDATE organisations SET org_name=%s,service_type=%s,governorate=%s,contact_phone=%s,"
                            "verification_method=%s,verified_date=CURRENT_DATE WHERE org_id=%s",
                            (*body.model_dump().values(), org_id)).rowcount
    if not done:
        raise HTTPException(status_code=404, detail="Organisation not found")
    return {"org_id": org_id}
