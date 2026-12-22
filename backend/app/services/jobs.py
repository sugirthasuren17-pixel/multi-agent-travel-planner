"""Runs a trip plan in a background thread and records each agent step as it happens.
The browser polls for progress, so long AI runs never hit a proxy timeout. In-memory until Phase 10."""
import threading
import time
import uuid
from collections import OrderedDict

from app.graph.workflow import trip_graph
from app.schemas.trip import TripRequest
from app.services import plan_store

MAX_JOBS = 50
_jobs: "OrderedDict[str, dict]" = OrderedDict()
_lock = threading.Lock()


def _stream(initial: dict):
    """The real workflow. Tests replace this with a fake that yields states."""
    return trip_graph.stream(initial, config={"recursion_limit": 50}, stream_mode="values")


def _entry_dict(entry) -> dict:
    return entry.model_dump() if hasattr(entry, "model_dump") else dict(entry)


def _finish(job_id: str, **fields) -> None:
    with _lock:
        job = _jobs.get(job_id)  # may be gone if the list evicted it: the plan is still saved below
        if job is not None:
            job.update(fields, finished=time.time())


def _run(job_id: str, request: TripRequest, owner_id: str | None) -> None:
    initial = {"request": request, "agent_log": [], "critic_history": [], "revision_count": 0, "feedback": {}}
    seen = 0
    final: dict = initial
    try:
        for state in _stream(initial):
            final = state
            log = state.get("agent_log", [])
            new_entries = [_entry_dict(e) for e in log[seen:]]
            seen = len(log)
            if new_entries:
                with _lock:
                    job = _jobs.get(job_id)
                    if job is not None:
                        job["logs"].extend(new_entries)
                        job["stage"] = new_entries[-1]["agent"]
        plan_id = plan_store.save(final, owner_id=owner_id)
        _finish(job_id, status="done", plan_id=plan_id, final_status=final.get("final_status"))
    except Exception as exc:  # any unexpected failure is reported to the user, never silently lost
        _finish(job_id, status="failed", error=str(exc)[:300])


def start(request: TripRequest, owner_id: str | None = None) -> str:
    job_id = uuid.uuid4().hex[:12]
    with _lock:
        _jobs[job_id] = {"status": "running", "owner_id": owner_id, "logs": [], "stage": "Starting", "plan_id": None,
                         "final_status": None, "error": None, "started": time.time(), "finished": None}
        while len(_jobs) > MAX_JOBS:
            _jobs.popitem(last=False)
    threading.Thread(target=_run, args=(job_id, request, owner_id), daemon=True).start()
    return job_id


def get(job_id: str, owner_id: str | None = None) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        if job is None or (owner_id is not None and job["owner_id"] != owner_id):
            return None
        end = job["finished"] or time.time()
        return {**job, "logs": list(job["logs"]), "elapsed_seconds": int(end - job["started"])}
