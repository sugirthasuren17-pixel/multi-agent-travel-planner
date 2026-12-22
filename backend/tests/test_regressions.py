"""Regression tests for bugs found during Phase 11 review. Each one fails on the old code."""
import threading
import time

from app.agents.common import log_entry
from app.schemas.trip import TripRequest
from app.services import jobs, plan_store
from datetime import date, timedelta


def _request(origin):
    start = date.today() + timedelta(days=7)
    return TripRequest(origin=origin, start_date=start, end_date=start + timedelta(days=2), budget=30000)


def test_running_job_still_saves_its_plan_after_it_is_evicted(monkeypatch):
    """Bug: when the job list dropped a job that was still running, the runner crashed on its next
    step and the finished plan was never saved. The plan must be saved even if the job record is gone."""
    release = threading.Event()

    def stream(initial):
        if initial["request"].origin == "Slow City":
            yield {**initial, "agent_log": [log_entry("Orchestrator", "started", "working")]}
            release.wait(5)  # the job is evicted while it waits here
            first = [log_entry("Orchestrator", "started", "working")]
            yield {**initial, "agent_log": first + [log_entry("Orchestrator", "completed", "done")], "final_status": "approved"}
        else:
            yield {**initial, "final_status": "approved"}

    monkeypatch.setattr(jobs, "_stream", stream)
    monkeypatch.setattr(jobs, "MAX_JOBS", 3)

    slow_id = jobs.start(_request("Slow City"))
    time.sleep(0.1)
    for _ in range(4):  # push the slow job out of the list
        fast_id = jobs.start(_request("Quick Town"))
        for _ in range(500):
            if jobs.get(fast_id)["status"] != "running":
                break
            time.sleep(0.01)
    assert jobs.get(slow_id) is None  # it really was evicted

    release.set()
    saved = []
    for _ in range(500):  # wait for THIS job's plan, not just any plan (earlier tests may still be saving)
        saved = [t for t in plan_store.list_trips() if t["origin"] == "Slow City"]
        if saved:
            break
        time.sleep(0.01)
    assert len(saved) == 1, "the finished plan of an evicted job must still be saved"
