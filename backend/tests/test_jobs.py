"""Background planning jobs: live steps, completion, failure reporting."""
import time
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api import trips
from app.main import app
from app.schemas.trip import TripRequest
from app.services import jobs, plan_store


def wait_for(job_id, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = jobs.get(job_id)
        if job["status"] != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("job did not finish")


def request():
    start = date.today() + timedelta(days=7)
    return TripRequest(origin="Chennai, India", start_date=start, end_date=start + timedelta(days=2), budget=30000)


@pytest.fixture(autouse=True)
def clean():
    plan_store._plans.clear()
    jobs._jobs.clear()


def test_job_streams_steps_then_saves_the_plan(monkeypatch):
    from app.agents.common import log_entry

    def fake_stream(initial):
        log = list(initial["agent_log"])
        yield {**initial, "agent_log": log}
        log = log + [log_entry("Destination Research", "completed", "Found 3 destination(s)")]
        yield {**initial, "agent_log": log}
        log = log + [log_entry("Travel Critic", "completed", "Approved")]
        yield {**initial, "agent_log": log, "final_status": "approved"}

    monkeypatch.setattr(jobs, "_stream", fake_stream)
    job_id = jobs.start(request())
    job = wait_for(job_id)
    assert job["status"] == "done" and job["final_status"] == "approved"
    assert [e["agent"] for e in job["logs"]] == ["Destination Research", "Travel Critic"]
    assert job["stage"] == "Travel Critic"
    assert plan_store.get(job["plan_id"])["final_status"] == "approved"


def test_job_failure_is_reported_not_lost(monkeypatch):
    def broken(initial):
        raise RuntimeError("quota exhausted")
        yield  # pragma: no cover

    monkeypatch.setattr(jobs, "_stream", broken)
    job = wait_for(jobs.start(request()))
    assert job["status"] == "failed" and "quota exhausted" in job["error"]
    assert job["plan_id"] is None


def test_job_api(monkeypatch):
    from app.agents.common import log_entry

    def fake_stream(initial):
        yield {**initial, "agent_log": [log_entry("Orchestrator", "completed", "Planned")], "final_status": "approved"}

    monkeypatch.setattr(jobs, "_stream", fake_stream)
    client = TestClient(app)
    body = {"origin": "Chennai, India", "start_date": str(date.today() + timedelta(days=7)),
            "end_date": str(date.today() + timedelta(days=9)), "budget": 30000}
    response = client.post("/trips/jobs", json=body)
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    wait_for(job_id)
    status = client.get(f"/trips/jobs/{job_id}").json()
    assert status["status"] == "done" and status["logs"][0]["message"] == "Planned"
    assert client.get("/trips/jobs/nope").status_code == 404
    assert client.post("/trips/jobs", json={**body, "budget": -1}).status_code == 422
