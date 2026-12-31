"""Tests for Phase 6: geography, scenarios, day regeneration and budget replanning (no internet needed)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.agents.common import log_entry
from app.api import trips
from app.graph import replan
from app.main import app
from app.schemas.trip import Activity, DaySuggestion, ItineraryDay, Place, StayOption, TransportOption, TripRequest
from app.services import plan_store
from app.services.gemini import GeminiError
from app.services.itinerary_geo import enrich_itinerary, match_place, travel_minutes
from app.schemas.trip import RouteResult
from app.services.scenarios import build_scenarios, daily_costs, top_costs, what_if_savings

from test_workflow import FakeGemini, activity, make_request, run  # noqa: F401  (run is a fixture)


def place(name, lon, lat=10.0):
    return Place(name=name, category="attraction", latitude=lat, longitude=lon)


def act(title, slot, cost=100, travel=0):
    return Activity(time_slot=slot, title=title, description="x", duration_hours=1.5, cost_per_person=cost,
                    travel_minutes_from_previous=travel, indoor=False, tags=["nature"])


def make_day(activities, number=1):
    return ItineraryDay(day_number=number, theme="t", activities=activities, food_cost_per_person=500,
                        local_transport_cost_total=300, day_date=date.today() + timedelta(days=number))


# ---------- place matching ----------
PLACES = [place("Eravikulam National Park", 77.05), place("Tea Museum", 77.06), place("Echo Point", 77.07)]


def test_match_place_variants():
    assert match_place("Visit Eravikulam National Park", PLACES).name == "Eravikulam National Park"
    assert match_place("tea museum", PLACES).name == "Tea Museum"
    assert match_place("Eravikulam Natl Park", PLACES).name == "Eravikulam National Park"  # fuzzy
    assert match_place("Sunset dinner by the lake", PLACES) is None
    assert match_place("Park", [place("Eravikulam National Park", 77.0)]) is None  # too short to trust


def test_travel_minutes_has_a_floor_and_grows_with_distance():
    assert travel_minutes(0.0) == 5
    assert travel_minutes(10) > travel_minutes(2) > 5


# ---------- geography ----------
def test_enrich_reorders_inside_a_slot_and_computes_travel(monkeypatch):
    places = [place("Alpha", 77.00), place("Bravo", 77.20), place("Charlie", 77.01), place("Delta", 77.02)]
    day = make_day([
        act("Alpha", "morning"), act("Bravo", "morning", travel=99), act("Charlie", "morning", travel=99),
        act("Delta", "afternoon", travel=99),
    ])
    from app.services import itinerary_geo
    monkeypatch.setattr(itinerary_geo, "get_route", lambda *args: RouteResult(
        distance_km=2.4, duration_hours=0.25, source="osrm", data_quality="routed",
        note="Road route from OSRM.",
    ))
    stats = enrich_itinerary([day], places)
    titles = [a.title for a in day.activities]
    assert titles == ["Bravo", "Alpha", "Charlie", "Delta"]  # shortest route; Delta stays in the afternoon
    assert stats == {"activities": 4, "matched": 4, "days_reordered": 1, "km_saved": stats["km_saved"]}
    assert stats["km_saved"] > 10
    assert day.activities[1].travel_source == "osrm"
    assert day.activities[1].travel_minutes_from_previous == 15  # routed duration replaces the AI guess


def test_enrich_never_moves_activities_across_slots():
    places = [place("Alpha", 77.00), place("Bravo", 77.50)]
    day = make_day([act("Alpha", "evening"), act("Bravo", "morning")])
    enrich_itinerary([day], places)
    assert [a.time_slot for a in day.activities] == ["morning", "evening"]


def test_unmatched_activities_keep_ai_estimates():
    day = make_day([act("Mystery dinner", "evening", travel=40), act("Secret garden", "evening", travel=25)])
    stats = enrich_itinerary([day], PLACES)
    assert stats["matched"] == 0
    assert [a.travel_minutes_from_previous for a in day.activities] == [40, 25]
    assert day.activities[0].latitude is None


# ---------- scenarios ----------
def options():
    t = [TransportOption(mode=m, description="x", duration_hours=8, cost_per_person_round_trip=c, pros=[], cons=[]) for m, c in (("Flight", 9000), ("Train", 4000), ("Bus", 3000))]
    s = [StayOption(stay_type=n, area="Centre", why="x", price_per_room_per_night=p, amenities=[], pros=[], cons=[]) for n, p in (("Resort", 4500), ("Budget hotel", 2500), ("Homestay", 1200))]
    return t, s


def test_scenarios_budget_balanced_comfort():
    req = make_request(budget=30000)
    t, s = options()
    scenarios = build_scenarios(req, t, s, flexible=10000, selected_t=1, selected_s=1)
    by_label = {sc.label: sc for sc in scenarios}
    assert set(by_label) == {"Budget", "Balanced", "Comfort"}
    assert by_label["Balanced"].total_estimated == round((8000 + 7500 + 10000) * 1.1)
    assert by_label["Budget"].total_estimated == round((6000 + 3600 + 10000) * 1.1)
    assert by_label["Comfort"].total_estimated == round((18000 + 13500 + 10000) * 1.1)
    assert by_label["Budget"].fits_budget and not by_label["Comfort"].fits_budget
    assert by_label["Budget"].difference_vs_selected < 0 < by_label["Comfort"].difference_vs_selected


def test_scenarios_merge_labels_when_options_coincide():
    req = make_request(budget=90000)
    t, s = options()
    scenarios = build_scenarios(req, t, s, flexible=10000, selected_t=0, selected_s=0)
    assert any(sc.label == "Balanced / Comfort" for sc in scenarios)


def test_scenarios_empty_without_options():
    assert build_scenarios(make_request(), [], [], 0, 0, 0) == []


def test_what_if_savings_values():
    req = make_request(budget=60000)  # 2 travellers, 4 days, 3 nights, 1 room
    t, s = options()
    tips = what_if_savings(req, t, s, selected_t=0, selected_s=0, flexible=8000)
    assert "Homestay" in tips[0] and "10,890 INR" in tips[0]  # (13500 - 3600) * 1.1
    assert "Bus" in tips[1] and "13,200 INR" in tips[1]  # (18000 - 6000) * 1.1
    assert "one day shorter" in tips[2] and "7,150 INR" in tips[2]  # (4500 + 8000 / 4) * 1.1


# ---------- cost analysis ----------
def test_daily_and_top_costs():
    req = make_request()
    days = [make_day([act("A", "morning", cost=1000), act("B", "evening", cost=200)], 1), make_day([act("C", "morning", cost=0)], 2)]
    costs = daily_costs(req, days)
    assert costs[0].activities == 2400 and costs[0].food == 1000 and costs[0].local_transport == 300 and costs[0].total == 3700
    assert costs[1].total == 1300
    t, s = options()
    top = top_costs(req, t[0], s[0], days, limit=3)
    assert [i.amount for i in top] == sorted((i.amount for i in top), reverse=True)
    assert (top[0].category, top[0].amount) == ("transport", 18000)
    assert (top[1].category, top[1].amount) == ("accommodation", 13500)
    assert all(i.amount > 0 for i in top)


# ---------- regenerate one day ----------
def cheap_day(number=2):
    return DaySuggestion(
        day_number=99, theme="Street food day",
        activities=[activity("morning", "Spice market walk", 2, 100, 0, True, ["food"]),
                    activity("afternoon", "Cooking class", 2, 300, 15, True, ["food", "culture"])],
        food_cost_per_person=400, local_transport_cost_total=150,
    )


def test_regenerate_day_replaces_only_that_day(run, monkeypatch):
    state, _ = run(make_request())
    before_titles = {d.day_number: [a.title for a in d.activities] for d in state["itinerary"]}
    prompts = []

    def fake(prompt, schema, system=None, retries=3):
        prompts.append(prompt)
        assert schema is DaySuggestion
        return cheap_day()

    monkeypatch.setattr(replan, "generate_structured", fake)
    new = replan.regenerate_day(state, 2, "more street food please")

    assert [a.title for a in new["itinerary"][1].activities] == ["Spice market walk", "Cooking class"]
    assert new["itinerary"][1].day_number == 2  # forced, whatever the AI says
    for number in (1, 3, 4):
        assert [a.title for a in new["itinerary"][number - 1].activities] == before_titles[number]
    assert "more street food please" in prompts[0]
    assert "Tea museum" in prompts[0]  # titles from the other days, so they are not repeated
    assert new["budget"] is not state["budget"]  # budget recalculated
    assert new["critic"] is not state["critic"]  # Critic re-checked
    assert new["agent_log"][-1].agent == "Orchestrator"
    assert any("Regenerated day 2" in e.message for e in new["agent_log"])
    assert len(state["itinerary"][1].activities) == 3  # original state untouched


def test_regenerate_day_rejects_unknown_day(run):
    state, _ = run(make_request())
    with pytest.raises(ValueError, match="Day 9 does not exist"):
        replan.regenerate_day(state, 9)


def test_regenerate_day_leaves_plan_alone_when_ai_fails(run, monkeypatch):
    state, _ = run(make_request())

    def broken(*a, **k):
        raise GeminiError("quota")

    monkeypatch.setattr(replan, "generate_structured", broken)
    with pytest.raises(GeminiError):
        replan.regenerate_day(state, 1)
    assert [a.title for a in state["itinerary"][0].activities][0] == "Tea museum"


# ---------- change the budget ----------
def test_lower_budget_that_cheaper_options_can_absorb_needs_no_new_itinerary(run):
    state, fake = run(make_request(budget=60000))
    calls_before = fake.itinerary_calls
    new = replan.change_budget(state, 28000)
    assert fake.itinerary_calls == calls_before  # only the budget step re-ran
    assert new["request"].budget == 28000
    assert new["budget"].total_estimated <= 28000
    assert new["budget"].optimisations  # switched to cheaper transport or stay
    assert new["final_status"] == "approved"
    assert state["request"].budget == 60000  # original state untouched


def test_much_lower_budget_triggers_the_critic_loop(run):
    state, fake = run(make_request(budget=60000))
    calls_before = fake.itinerary_calls
    new = replan.change_budget(state, 22000)
    assert fake.itinerary_calls > calls_before  # the itinerary was sent back for cuts
    assert new["revision_count"] >= 1
    assert any("Budget changed" in e.message for e in new["agent_log"])


# ---------- API ----------
@pytest.fixture
def client(run, monkeypatch):
    state, _ = run(make_request())
    monkeypatch.setattr(trips, "run_trip", lambda request: state)
    monkeypatch.setattr(replan, "generate_structured", lambda *a, **k: cheap_day())
    return TestClient(app)


BODY = {"origin": "Chennai, India", "start_date": str(date.today() + timedelta(days=7)),
        "end_date": str(date.today() + timedelta(days=10)), "budget": 60000, "travellers": 2}


def test_api_plan_get_regenerate_and_budget(client):
    created = client.post("/trips/plan", json=BODY)
    assert created.status_code == 200
    plan_id = created.json()["plan_id"]
    assert created.json()["final_status"] == "approved"

    assert client.get(f"/trips/{plan_id}").json()["selected_destination"]["name"] == "Munnar"

    regen = client.post(f"/trips/{plan_id}/regenerate-day", json={"day_number": 2, "instruction": "food"})
    assert regen.status_code == 200
    assert regen.json()["itinerary"][1]["theme"] == "Street food day"
    assert client.get(f"/trips/{plan_id}").json()["itinerary"][1]["theme"] == "Street food day"  # saved

    budget = client.post(f"/trips/{plan_id}/budget", json={"budget": 50000})
    assert budget.status_code == 200
    assert budget.json()["request"]["budget"] == 50000


def test_api_errors_are_clear(client):
    assert client.get("/trips/doesnotexist").status_code == 404
    plan_id = client.post("/trips/plan", json=BODY).json()["plan_id"]
    assert client.post(f"/trips/{plan_id}/regenerate-day", json={"day_number": 99}).status_code == 400
    assert client.post(f"/trips/{plan_id}/regenerate-day", json={"day_number": 0}).status_code == 422
    assert client.post(f"/trips/{plan_id}/budget", json={"budget": -5}).status_code == 422
    assert client.post("/trips/plan", json={**BODY, "end_date": str(date.today())}).status_code == 422
