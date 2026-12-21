"""Temporary in-memory storage for generated plans. Phase 10 replaces this with the database."""
import threading
import uuid
from collections import OrderedDict

MAX_PLANS = 50
MAX_UNDO = 5
_plans: "OrderedDict[str, dict]" = OrderedDict()
_history: dict[str, list[dict]] = {}  # earlier versions of each plan, for undo
_lock = threading.Lock()


def save(state: dict) -> str:
    plan_id = uuid.uuid4().hex[:12]
    with _lock:
        _plans[plan_id] = state
        while len(_plans) > MAX_PLANS:
            oldest, _ = _plans.popitem(last=False)
            _history.pop(oldest, None)
    return plan_id


def get(plan_id: str) -> dict | None:
    with _lock:
        return _plans.get(plan_id)


def update(plan_id: str, state: dict) -> None:
    """Replaces the plan and remembers the previous version so the change can be undone."""
    with _lock:
        if plan_id in _plans:
            stack = _history.setdefault(plan_id, [])
            stack.append(_plans[plan_id])
            del stack[:-MAX_UNDO]
            _plans[plan_id] = state


def can_undo(plan_id: str) -> bool:
    with _lock:
        return bool(_history.get(plan_id))


def undo(plan_id: str) -> dict | None:
    with _lock:
        stack = _history.get(plan_id)
        if not stack or plan_id not in _plans:
            return None
        _plans[plan_id] = stack.pop()
        return _plans[plan_id]
