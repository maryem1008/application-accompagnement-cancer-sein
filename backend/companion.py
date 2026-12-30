"""Companion without generative AI: distress first, then medical limits, then card search."""
import json, re, time, unicodedata
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.app import DEMO_MODE, current_user, db

router = APIRouter(prefix="/api/v1/companion")
STOP = set("les des une pour avec que qui est sur dans mes mon pas comment quoi je tu il elle nous vous".split())
DARIJA = set("chnowa chnoua barcha 3andi nheb kifech 3lech برشا شنوة علاش نحب توا كيفاش".split())


def config() -> dict:  # read on each call: editable without restart or rebuild
    return json.loads(Path(__file__).with_name("companion_config.json").read_text(encoding="utf-8"))


def normalize(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return text.replace("ـ", "").replace("ة", "ه").replace("ى", "ي").replace("’", "'")


def contains(text: str, keywords: list) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(normalize(k))}(?!\w)", text) for k in keywords)


def language(raw: str) -> str:
    arabic, latin = bool(re.search("[\u0600-\u06ff]", raw)), bool(re.search("[a-zA-Z]", raw))
    if arabic and latin:
        return "Mixed"
    if DARIJA & set(re.findall(r"\w+", raw.lower())):
        return "Darija"
    return "MSA" if arabic else "French"


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID | None = None
    text: str = Field(min_length=1, max_length=500)


class Rating(BaseModel):
    rating: int = Field(ge=1, le=5)


class OfflineAlert(BaseModel):
    occurred_at: datetime


def add_event(conn, user_pid, session_id, when=None):
    conn.execute(
        "INSERT INTO safety_events (user_pid,session_id,severity,action_taken,flagged_at) "
        "VALUES (%s,%s,'High','Resource shared',coalesce(%s,now()))", (user_pid, session_id, when))


def search(conn, text: str, synonyms: dict):
    words = {w for w in re.findall(r"\w+", text) if len(w) > 2 and w not in STOP}
    words |= {normalize(v) for k, v in synonyms.items() if normalize(k) in words}
    rows = conn.execute(
        "SELECT content_id,title,topic,content_text,source_reference,is_fictional FROM kb_items "
        "WHERE approval_status='Clinically approved' AND (is_fictional=FALSE OR %s=TRUE) "
        "AND (expiry_date IS NULL OR expiry_date >= CURRENT_DATE) ORDER BY content_id", (DEMO_MODE,)).fetchall()

    def score(row):
        head = set(re.findall(r"\w+", normalize(row[1] + " " + row[2])))
        body = set(re.findall(r"\w+", normalize(row[3])))
        return 3 * len(words & head) + len(words & body)

    best = max(rows, key=score, default=None)
    return best if best and score(best) >= 2 else None


@router.get("/config")
def get_config(user: dict = Depends(current_user)) -> dict:
    c = config()
    return {k: c[k] for k in ("version", "distress_keywords", "help_resources")}


@router.post("/messages", status_code=201)
def send_message(body: Message, user: dict = Depends(current_user)) -> dict:
    start, c, text, pid = time.monotonic(), config(), normalize(body.text), user["user_pid"]
    with db() as conn:
        session = body.session_id
        if session is None:
            session = conn.execute("INSERT INTO chat_sessions (user_pid,channel) VALUES (%s,'App') RETURNING session_id", (pid,)).fetchone()[0]
        elif not conn.execute("SELECT 1 FROM chat_sessions WHERE session_id=%s AND user_pid=%s", (session, pid)).fetchone():
            raise HTTPException(status_code=404, detail="Session not found")
        row = None
        if contains(text, c["distress_keywords"]):
            kind = "distress"
            add_event(conn, pid, session)
        elif contains(text, c["medical_keywords"]):
            kind = "medical"
        else:
            row = search(conn, text, c["synonyms"])
            kind = "card" if row else "none"
        lang, topic = language(body.text), row[2] if row else None
        insert = ("INSERT INTO messages (session_id,content_id,sender_role,message_text,detected_language,topic_tag,"
                  "distress_flag,response_latency_ms,kb_version,message_timestamp) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,clock_timestamp()) RETURNING message_id")
        conn.execute(insert, (session, None, "User", body.text, lang, topic, kind == "distress", None, None))
        reply = row[1] if row else {"distress": "Ressources d'aide affichées", "medical": "Orientation vers l'équipe soignante",
                                    "none": "Aucune fiche trouvée, annuaire proposé"}[kind]
        message_id = conn.execute(insert, (session, row[0] if row else None, "AI", reply, lang, topic, kind == "distress",
                                           int((time.monotonic() - start) * 1000), c["version"])).fetchone()[0]
    card = {"title": row[1], "content_text": row[3], "source_reference": row[4], "demo_only": bool(row[5])} if row else None
    return {"session_id": str(session), "message_id": str(message_id), "kind": kind, "card": card}


@router.post("/messages/{message_id}/feedback")
def rate(message_id: UUID, body: Rating, user: dict = Depends(current_user)) -> dict:
    with db() as conn:
        done = conn.execute(
            "UPDATE messages m SET user_feedback=%s FROM chat_sessions s WHERE m.session_id=s.session_id "
            "AND m.message_id=%s AND m.sender_role='AI' AND s.user_pid=%s", (body.rating, message_id, user["user_pid"])).rowcount
    if not done:
        raise HTTPException(status_code=404, detail="Message not found")
    return {"rating": body.rating}


@router.post("/offline-alerts", status_code=201)
def offline_alert(body: OfflineAlert, user: dict = Depends(current_user)) -> dict:
    with db() as conn:
        add_event(conn, user["user_pid"], None, min(body.occurred_at, datetime.now(timezone.utc)))
    return {"status": "recorded"}
