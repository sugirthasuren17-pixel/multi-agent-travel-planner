"""Temporary in-memory storage for generated plans. Phase 10 replaces this with the database."""
import threading
import uuid
from collections import OrderedDict

MAX_PLANS = 50
_plans: "OrderedDict[str, dict]" = OrderedDict()
_lock = threading.Lock()


def save(state: dict) -> str:
    plan_id = uuid.uuid4().hex[:12]
    with _lock:
        _plans[plan_id] = state
        while len(_plans) > MAX_PLANS:
            _plans.popitem(last=False)
    return plan_id


def get(plan_id: str) -> dict | None:
    with _lock:
        return _plans.get(plan_id)


def update(plan_id: str, state: dict) -> None:
    with _lock:
        if plan_id in _plans:
            _plans[plan_id] = state
