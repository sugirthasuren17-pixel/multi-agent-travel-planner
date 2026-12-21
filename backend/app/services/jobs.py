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


def _run(job_id: str, request: TripRequest) -> None:
    initial = {"request": request, "agent_log": [], "critic_history": [], "revision_count": 0, "feedback": {}}
    seen = 0
    final: dict = initial
    try:
        for state in _stream(initial):
            final = state
            new_entries = [_entry_dict(e) for e in state.get("agent_log", [])[seen:]]
            seen = len(state.get("agent_log", []))
            with _lock:
                job = _jobs[job_id]
                job["logs"].extend(new_entries)
                if new_entries:
                    job["stage"] = new_entries[-1]["agent"]
        plan_id = plan_store.save(final)
        with _lock:
            job = _jobs[job_id]
            job.update(status="done", plan_id=plan_id, final_status=final.get("final_status"), finished=time.time())
    except Exception as exc:  # any unexpected failure is reported to the user, never silently lost
        with _lock:
            _jobs[job_id].update(status="failed", error=str(exc)[:300], finished=time.time())


def start(request: TripRequest) -> str:
    job_id = uuid.uuid4().hex[:12]
    with _lock:
        _jobs[job_id] = {"status": "running", "logs": [], "stage": "Starting", "plan_id": None,
                         "final_status": None, "error": None, "started": time.time(), "finished": None}
        while len(_jobs) > MAX_JOBS:
            _jobs.popitem(last=False)
    threading.Thread(target=_run, args=(job_id, request), daemon=True).start()
    return job_id


def get(job_id: str) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return None
        end = job["finished"] or time.time()
        return {**job, "logs": list(job["logs"]), "elapsed_seconds": int(end - job["started"])}
