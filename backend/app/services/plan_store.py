"""Saved trips in the database. Every read and change can be limited to one owner, so users only see their own trips."""
import json
import uuid

from app.db import database as db
from app.db.database import Trip
from app.services.serialize import decode, encode

MAX_UNDO = 5
COPY_FIELDS = ("origin", "destination", "start_date", "end_date", "budget", "currency", "final_status", "state_json")


def _title_for(state: dict) -> str:
    req = state["request"]
    dest = state.get("selected_destination")
    if dest:
        return f"{dest.name.split(',')[0]}, {req.start_date:%d %b %Y}"[:200]
    return f"Trip from {req.origin}"[:200]


def _columns(state: dict) -> dict:
    req = state["request"]
    dest = state.get("selected_destination")
    return {
        "origin": req.origin[:200],
        "destination": (dest.name if dest else "")[:200],
        "start_date": req.start_date.isoformat(),
        "end_date": req.end_date.isoformat(),
        "budget": req.budget,
        "currency": req.currency,
        "final_status": state.get("final_status") or "",
        "state_json": encode(state),
    }


def _visible(row: Trip | None, owner_id: str | None) -> Trip | None:
    """A trip is visible if it exists and (when an owner is given) belongs to that owner."""
    if row is None or (owner_id is not None and row.owner_id != owner_id):
        return None
    return row


def _summary(row: Trip) -> dict:
    return {
        "plan_id": row.id, "title": row.title, "origin": row.origin, "destination": row.destination,
        "start_date": row.start_date, "end_date": row.end_date, "budget": row.budget, "currency": row.currency,
        "final_status": row.final_status, "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
    }


def save(state: dict, title: str | None = None, owner_id: str | None = None) -> str:
    plan_id = uuid.uuid4().hex[:12]
    with db.session() as s:
        s.add(Trip(id=plan_id, owner_id=owner_id, title=(title or _title_for(state))[:200], history_json="[]", **_columns(state)))
        s.commit()
    return plan_id


def get(plan_id: str, owner_id: str | None = None) -> dict | None:
    with db.session() as s:
        row = _visible(s.get(Trip, plan_id), owner_id)
        return decode(row.state_json) if row else None


def update(plan_id: str, state: dict) -> None:
    """Saves a new version of the plan and keeps the previous one so it can be undone. Callers check ownership first."""
    with db.session() as s:
        row = s.get(Trip, plan_id)
        if row is None:
            return
        history = (json.loads(row.history_json) + [row.state_json])[-MAX_UNDO:]
        for key, value in _columns(state).items():
            setattr(row, key, value)
        row.history_json = json.dumps(history)
        row.updated_at = db.utcnow()
        s.commit()


def can_undo(plan_id: str) -> bool:
    with db.session() as s:
        row = s.get(Trip, plan_id)
        return bool(row and json.loads(row.history_json))


def undo(plan_id: str) -> dict | None:
    with db.session() as s:
        row = s.get(Trip, plan_id)
        if row is None:
            return None
        history = json.loads(row.history_json)
        if not history:
            return None
        previous = decode(history.pop())
        row.history_json = json.dumps(history)
        for key, value in _columns(previous).items():
            setattr(row, key, value)
        row.updated_at = db.utcnow()
        s.commit()
        return previous


def list_trips(owner_id: str | None = None) -> list[dict]:
    with db.session() as s:
        query = s.query(Trip)
        if owner_id is not None:
            query = query.filter(Trip.owner_id == owner_id)
        return [_summary(r) for r in query.order_by(Trip.updated_at.desc()).all()]


def rename(plan_id: str, title: str, owner_id: str | None = None) -> bool:
    with db.session() as s:
        row = _visible(s.get(Trip, plan_id), owner_id)
        if row is None:
            return False
        row.title = title[:200]
        s.commit()
        return True


def delete(plan_id: str, owner_id: str | None = None) -> bool:
    with db.session() as s:
        row = _visible(s.get(Trip, plan_id), owner_id)
        if row is None:
            return False
        s.delete(row)  # chat messages are removed with it
        s.commit()
        return True


def duplicate(plan_id: str, owner_id: str | None = None) -> str | None:
    with db.session() as s:
        row = _visible(s.get(Trip, plan_id), owner_id)
        if row is None:
            return None
        new_id = uuid.uuid4().hex[:12]
        copy = Trip(id=new_id, owner_id=row.owner_id, title=(row.title + " (copy)")[:200], history_json="[]",
                    **{f: getattr(row, f) for f in COPY_FIELDS})
        s.add(copy)
        s.commit()
        return new_id
