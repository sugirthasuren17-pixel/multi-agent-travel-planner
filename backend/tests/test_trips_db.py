"""Phase 10: saved trips, reopening after a restart, undo history, trip management and PDF export."""
import pytest
from fastapi.testclient import TestClient

from app.db import database
from app.main import app
from app.services import chat_store, pdf_export, plan_store
from app.services.serialize import decode, encode

from conftest import TEST_USER
from test_workflow import make_request, run  # noqa: F401  (run is a fixture)


def test_serialisation_keeps_every_part_of_the_plan(run):
    state, _ = run(make_request())
    back = decode(encode(state))
    assert back["request"] == state["request"]
    assert back["budget"].model_dump() == state["budget"].model_dump()
    assert back["selected_destination"].name == "Munnar"
    assert [d.day_date for d in back["itinerary"]] == [d.day_date for d in state["itinerary"]]
    assert back["itinerary"][0].activities[0].title == state["itinerary"][0].activities[0].title
    assert back["critic_history"][0].summary == state["critic_history"][0].summary
    assert back["agent_log"][0].agent == state["agent_log"][0].agent
    assert back["places"]["attractions"][0].name == "Eravikulam National Park"
    assert back["road_route"].source == state["road_route"].source
    assert back.get("locked_stay_index") is None  # not set unless the traveller picked a stay


def test_a_saved_plan_is_still_there_after_a_restart(run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    url = str(database._engine.url)
    database.configure(url)  # simulate restarting the server: a brand-new connection
    loaded = plan_store.get(plan_id)
    assert loaded["budget"].total_estimated == state["budget"].total_estimated
    row = plan_store.list_trips()[0]
    assert row["plan_id"] == plan_id and row["destination"] == "Munnar" and row["title"].startswith("Munnar")


def test_updates_keep_a_capped_undo_history(run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    for n in range(6):
        plan_store.update(plan_id, {**state, "final_status": f"version {n}"})
    assert plan_store.get(plan_id)["final_status"] == "version 5"
    undone = plan_store.undo(plan_id)
    assert undone["final_status"] == "version 4"  # the most recent previous version
    for _ in range(4):
        plan_store.undo(plan_id)
    assert plan_store.undo(plan_id) is None  # 5 steps of history only
    assert not plan_store.can_undo(plan_id)


def test_rename_duplicate_and_delete(run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    assert plan_store.rename(plan_id, "Summer in the hills")
    copy_id = plan_store.duplicate(plan_id)
    titles = {t["plan_id"]: t["title"] for t in plan_store.list_trips()}
    assert titles[plan_id] == "Summer in the hills" and titles[copy_id] == "Summer in the hills (copy)"
    assert plan_store.get(copy_id)["budget"].total_estimated == state["budget"].total_estimated
    assert plan_store.delete(copy_id)
    assert plan_store.get(copy_id) is None


def test_deleting_a_trip_deletes_its_chat(run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    chat_store.add(plan_id, "user", "hello")
    chat_store.add(plan_id, "assistant", "hi")
    assert plan_store.delete(plan_id)
    assert chat_store.history(plan_id) == []
    with database.session() as s:
        assert s.query(database.ChatMessage).count() == 0  # nothing left behind


def test_unknown_trips_are_handled_without_crashing():
    assert plan_store.get("nope") is None
    assert plan_store.rename("nope", "x") is False
    assert plan_store.delete("nope") is False
    assert plan_store.duplicate("nope") is None
    assert plan_store.undo("nope") is None
    assert plan_store.list_trips() == []


def test_chat_history_is_kept_in_order(run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    for n in range(25):
        chat_store.add(plan_id, "user", f"message {n}")
    history = chat_store.history(plan_id)
    assert len(history) == chat_store.MAX_TURNS
    assert history[0].text == "message 5" and history[-1].text == "message 24"


def test_trip_management_api(run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    client = TestClient(app)

    listed = client.get("/trips").json()["trips"]
    assert listed[0]["plan_id"] == plan_id

    renamed = client.patch(f"/trips/{plan_id}", json={"title": "  Hill trip  "})
    assert renamed.status_code == 200 and renamed.json()["title"] == "Hill trip"
    assert client.patch(f"/trips/{plan_id}", json={"title": "   "}).status_code == 422
    assert client.patch("/trips/nope", json={"title": "x"}).status_code == 404

    copied = client.post(f"/trips/{plan_id}/duplicate")
    assert copied.status_code == 201 and copied.json()["plan_id"] != plan_id
    assert client.get(f"/trips/{copied.json()['plan_id']}").status_code == 200

    assert client.delete(f"/trips/{plan_id}").status_code == 204
    assert client.get(f"/trips/{plan_id}").status_code == 404
    assert client.delete(f"/trips/{plan_id}").status_code == 404


def test_pdf_download(run):
    state, _ = run(make_request())
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    response = TestClient(app).get(f"/trips/{plan_id}/pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert f"wayfinder-{plan_id}.pdf" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF") and response.content.rstrip().endswith(b"%%EOF")
    assert TestClient(app).get("/trips/nope/pdf").status_code == 404


def test_pdf_content_is_complete_and_labelled(run):
    state, _ = run(make_request())
    blocks = pdf_export.blocks_for(state)
    headings = [v for k, v in blocks if k in ("h1", "h2")]
    assert headings[0] == "Munnar"
    assert "Budget (estimates)" in headings and "Options considered" in headings
    assert sum(h.startswith("Day ") for h in headings) == 4
    tables = [t for k, t in blocks if k == "table"]
    budget_table = next(t for t in tables if t[0][0] == "Item")
    assert [r[0] for r in budget_table][-1] == "Remaining"
    assert any("AI estimate" in v for k, v in blocks if k == "note")
    assert any("Nothing has been booked" in v for k, v in blocks if k == "note")
    assert any(v.startswith("Travel Critic:") for k, v in blocks if k == "bullet")
    assert any("(chosen)" in r[0] for t in tables for r in t)  # the chosen transport and stay are marked
    pdf = pdf_export.render_pdf(blocks)
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000


def test_pdf_survives_characters_that_break_markup(run):
    state, _ = run(make_request())
    state["selected_destination"] = state["selected_destination"].model_copy(update={"name": "Tom & Jerry <Town>"})
    pdf = pdf_export.trip_pdf(state)
    assert pdf.startswith(b"%PDF")
