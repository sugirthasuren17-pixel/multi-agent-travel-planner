"""Chat history per trip, saved in the database."""
from app.db import database as db
from app.db.database import ChatMessage, Trip
from app.schemas.chat import ChatTurn

MAX_TURNS = 20


def history(plan_id: str) -> list[ChatTurn]:
    with db.session() as s:
        rows = (s.query(ChatMessage).filter(ChatMessage.trip_id == plan_id)
                .order_by(ChatMessage.id.desc()).limit(MAX_TURNS).all())
        return [ChatTurn(role=r.role, text=r.text, action=r.action) for r in reversed(rows)]


def add(plan_id: str, role: str, text: str, action: str | None = None) -> None:
    with db.session() as s:
        s.add(ChatMessage(trip_id=plan_id, role=role, text=text, action=action))
        s.commit()


def focus_day(plan_id: str) -> int | None:
    with db.session() as s:
        row = s.get(Trip, plan_id)
        return row.focus_day if row else None


def set_focus_day(plan_id: str, day: int | None) -> None:
    with db.session() as s:
        row = s.get(Trip, plan_id)
        if row is not None:
            row.focus_day = day
            s.commit()


def clear() -> None:
    """Forgets all chat messages and focus days (used by tests)."""
    with db.session() as s:
        s.query(ChatMessage).delete()
        s.query(Trip).update({Trip.focus_day: None})
        s.commit()
