"""Temporary in-memory chat history, one conversation per plan. Phase 10 moves this to the database."""
import threading
from collections import defaultdict

from app.schemas.chat import ChatTurn

MAX_TURNS = 20
_turns: dict[str, list[ChatTurn]] = defaultdict(list)
_focus: dict[str, int] = {}  # the day the conversation is currently about
_lock = threading.Lock()


def history(plan_id: str) -> list[ChatTurn]:
    with _lock:
        return list(_turns[plan_id])


def add(plan_id: str, role: str, text: str, action: str | None = None) -> None:
    with _lock:
        _turns[plan_id].append(ChatTurn(role=role, text=text, action=action))
        del _turns[plan_id][:-MAX_TURNS]


def focus_day(plan_id: str) -> int | None:
    with _lock:
        return _focus.get(plan_id)


def set_focus_day(plan_id: str, day: int | None) -> None:
    with _lock:
        if day is None:
            _focus.pop(plan_id, None)
        else:
            _focus[plan_id] = day


def clear() -> None:
    with _lock:
        _turns.clear()
        _focus.clear()
