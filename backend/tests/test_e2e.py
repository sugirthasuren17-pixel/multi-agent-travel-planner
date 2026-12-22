"""End to end: one HTTP client walks through the whole product, from planning to deleting a trip.
AI and internet services are replaced with fakes, so this runs anywhere. smoke_test.py checks the real ones."""
import time
from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.graph import workflow
from app.main import app
from app.schemas.chat import ChatIntent, Intent
from app.schemas.map import RouteLine
from app.schemas.trip import RouteResult
from app.services import compare, http, jobs, map_data
from app.services.gemini import GeminiError

from conftest import TEST_USER
from test_workflow import make_request, run  # noqa: F401  (run installs the fake agents)

FIXED = {"latitude": 13.08, "longitude": 80.27, "display_name": "Chennai"}


@pytest.fixture
def world(run, monkeypatch):
    """Fake agents (from run), no internet (every web call fails fast), and a fake chat intent parser."""
    run(make_request())  # installs the fake agents into the workflow module
    monkeypatch.setattr(jobs, "_stream", lambda initial: workflow.build_graph().stream(
        initial, config={"recursion_limit": 50}, stream_mode="values"))
    monkeypatch.setattr(http, "_transport", httpx.MockTransport(lambda r: httpx.Response(404)))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    monkeypatch.setattr(map_data, "geocode", lambda q: FIXED)
    monkeypatch.setattr(compare, "geocode", lambda q: FIXED)
    def fake_route(*args):
        return RouteResult(distance_km=300, duration_hours=6, source="straight-line-estimate", data_quality="estimate", note="fake")

    def fake_line(points):
        return RouteLine(coordinates=[list(p) for p in points], distance_km=10, duration_min=20, legs=[],
                         source="straight-line-estimate", data_quality="estimate", note="fake")

    monkeypatch.setattr(compare, "get_route", fake_route)
    monkeypatch.setattr(map_data, "get_route_line", fake_line)

    def intent(prompt, schema, system=None, retries=4):
        text = prompt.split("<traveller_message>")[1].split("</traveller_message>")[0].lower()
        if "budget" in text:
            return ChatIntent(intent=Intent.CHANGE_BUDGET, new_budget=30000)
        if "undo" in text:
            return ChatIntent(intent=Intent.UNDO)
        if "compare" in text:
            return ChatIntent(intent=Intent.COMPARE_DESTINATIONS)
        return ChatIntent(intent=Intent.UNCLEAR, answer="Could you say that another way?")

    monkeypatch.setattr("app.graph.chat.generate_structured", intent)
    return TestClient(app)


def wait_for_job(client, job_id, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/trips/jobs/{job_id}").json()
        if job["status"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("the planning job never finished")


BODY = {"origin": "Chennai, India", "start_date": str(date.today() + timedelta(days=7)),
        "end_date": str(date.today() + timedelta(days=10)), "budget": 40000, "travellers": 2,
        "interests": ["nature", "food"]}


def test_the_whole_product_works_end_to_end(world):
    client = world

    # 1. Plan a trip in the background and watch it finish.
    job_id = client.post("/trips/jobs", json=BODY).json()["job_id"]
    job = wait_for_job(client, job_id)
    assert job["status"] == "done", job.get("error")
    assert job["logs"] and any(e["agent"] == "Travel Critic" for e in job["logs"])
    plan_id = job["plan_id"]

    # 2. The dashboard data is there.
    plan = client.get(f"/trips/{plan_id}").json()
    assert plan["selected_destination"]["name"] == "Munnar"
    assert len(plan["itinerary"]) == 4 and plan["budget"]["total_estimated"] > 0
    assert client.get(f"/trips/{plan_id}/compare").json()["rows"]
    assert client.get(f"/trips/{plan_id}/explain").json()

    # 3. The map.
    assert client.get(f"/trips/{plan_id}/map").json()["destination"]["name"] == "Munnar"

    # 4. The assistant answers, changes the plan, and undoes it.
    assert "Munnar" in client.post(f"/trips/{plan_id}/chat", json={"message": "compare destinations"}).json()["reply"]
    changed = client.post(f"/trips/{plan_id}/chat", json={"message": "set the budget to 30000"}).json()
    assert changed["changed"] and changed["can_undo"]
    assert client.get(f"/trips/{plan_id}").json()["request"]["budget"] == 30000
    assert client.post(f"/trips/{plan_id}/chat", json={"message": "undo"}).json()["changed"]
    assert client.get(f"/trips/{plan_id}").json()["request"]["budget"] == 40000
    assert len(client.get(f"/trips/{plan_id}/chat").json()["messages"]) == 6

    # 5. Manage the trip and export it.
    assert any(t["plan_id"] == plan_id for t in client.get("/trips").json()["trips"])
    assert client.patch(f"/trips/{plan_id}", json={"title": "Hill trip"}).json()["title"] == "Hill trip"
    copy_id = client.post(f"/trips/{plan_id}/duplicate").json()["plan_id"]
    pdf = client.get(f"/trips/{copy_id}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    # 6. Delete, and check it is really gone.
    assert client.delete(f"/trips/{plan_id}").status_code == 204
    assert client.get(f"/trips/{plan_id}").status_code == 404
    assert client.get(f"/trips/{plan_id}/map").status_code == 404
    assert all(t["plan_id"] != plan_id for t in client.get("/trips").json()["trips"])


def test_the_app_keeps_working_when_the_ai_is_down(world, monkeypatch):
    """Planning and reading still work; the chat says what happened instead of failing."""
    def down(*a, **k):
        raise GeminiError("503 UNAVAILABLE")

    monkeypatch.setattr("app.graph.chat.generate_structured", down)
    client = world
    job = wait_for_job(client, client.post("/trips/jobs", json=BODY).json()["job_id"])
    assert job["status"] == "done"
    plan_id = job["plan_id"]
    assert client.get(f"/trips/{plan_id}").status_code == 200
    reply = client.post(f"/trips/{plan_id}/chat", json={"message": "tell me something"}).json()
    assert reply["action"] == "unavailable" and "AI service is unavailable" in reply["reply"]
    assert client.post(f"/trips/{plan_id}/chat", json={"message": "compare destinations"}).json()["action"] == "compare_destinations"
