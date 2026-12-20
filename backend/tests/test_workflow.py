"""Tests the LangGraph workflow with fake agents and a fake Gemini, so no internet or API key is needed."""
from datetime import date, timedelta

import pytest

from app.agents import accommodation, itinerary, transport
from app.agents.common import log_entry
from app.graph import workflow
from app.services.gemini import GeminiError
from app.schemas.trip import (
    ActivitySuggestion,
    DailyWeather,
    DaySuggestion,
    Destination,
    ItineraryPlan,
    Place,
    RouteResult,
    StayResearch,
    StaySuggestion,
    TransportResearch,
    TransportSuggestion,
    TripRequest,
    WeatherReport,
)

START = date.today() + timedelta(days=7)


def make_request(budget=60000):
    return TripRequest(
        origin="Chennai, India",
        start_date=START,
        end_date=START + timedelta(days=3),
        budget=budget,
        travellers=2,
        interests=["nature", "food"],
        transport_pref="train or bus",
    )


def fake_destination_agent(state):
    dest = Destination(
        name="Munnar", country="India", region="Kerala", why_it_fits="Hills and tea gardens",
        top_attractions=["Tea Museum"], hidden_gems=["Top Station"], best_for=["nature"],
        typical_daily_cost_per_person=2500, suitability_score=9, drawbacks=[],
        latitude=10.08, longitude=77.06,
    )
    return {"destinations": [dest], "agent_log": [log_entry("Destination Research", "completed", "fake")]}


def fake_empty_destination_agent(state):
    return {"destinations": [], "agent_log": [log_entry("Destination Research", "failed", "fake failure")]}


def fake_weather_agent(state):
    days = [
        DailyWeather(day=START + timedelta(days=i), condition="Rain" if i == 2 else "Clear",
                     temp_max_c=24, temp_min_c=14, rain_mm=30 if i == 2 else 0)
        for i in range(4)
    ]
    report = WeatherReport(destination="Munnar", source="fake", data_quality="forecast", note="fake", daily=days)
    return {"weather": [report], "agent_log": [log_entry("Weather Intelligence", "completed", "fake")]}


def activity(slot, title, hours, cost, travel, indoor, tags):
    return ActivitySuggestion(time_slot=slot, title=title, description="x", duration_hours=hours,
                              cost_per_person=cost, travel_minutes_from_previous=travel, indoor=indoor, tags=tags)


def bad_plan():
    """Too expensive, an unrealistic 15-hour day, and an outdoor-only rainy day 3."""
    days = []
    for n in range(1, 5):
        if n == 2:
            acts = [activity("morning", "Trek", 6, 2500, 0, False, ["nature"]),
                    activity("afternoon", "Safari", 6, 2500, 30, False, ["nature"]),
                    activity("evening", "Dinner show", 2, 2500, 30, True, ["food"])]
        else:
            acts = [activity("morning", "Walk", 2, 2500, 0, n != 3, ["nature"]),
                    activity("afternoon", "Market", 2, 2500, 20, n != 3, ["food"]),
                    activity("evening", "Dinner", 2, 2500, 20, n != 3, ["food"])]
        days.append(DaySuggestion(day_number=n, theme="t", activities=acts, food_cost_per_person=1500, local_transport_cost_total=800))
    return ItineraryPlan(days=days, notes="expensive plan")


def good_plan():
    days = []
    for n in range(1, 5):
        indoor = True
        acts = [activity("morning", "Tea museum", 2, 300, 0, indoor, ["nature"]),
                activity("afternoon", "Local lunch tour", 2, 400, 20, indoor, ["food"]),
                activity("evening", "Viewpoint", 1.5, 0, 20, n != 3, ["nature"])]
        days.append(DaySuggestion(day_number=n, theme="t", activities=acts, food_cost_per_person=600, local_transport_cost_total=300))
    return ItineraryPlan(days=days, notes="cheap plan")


def fake_places_lookup(state):
    places = {
        "attractions": [Place(name="Eravikulam National Park", category="attraction", latitude=10.2, longitude=77.0)],
        "lodging": [Place(name="Tea Valley Inn", category="hotel", latitude=10.1, longitude=77.1)],
    }
    return {"places": places, "agent_log": [log_entry("Places Lookup", "completed", "fake")]}


class FakeGemini:
    """Pretends to be Gemini. `fixes_when_asked=False` makes the itinerary agent ignore Critic feedback."""

    def __init__(self, fixes_when_asked=True, transport_failures=0):
        self.fixes = fixes_when_asked
        self.transport_failures = transport_failures  # how many times transport research fails before working
        self.transport_calls = 0
        self.itinerary_calls = 0
        self.itinerary_prompts = []

    def __call__(self, prompt, schema, system=None, retries=3):
        if schema is TransportResearch:
            self.transport_calls += 1
            if self.transport_calls <= self.transport_failures:
                raise GeminiError("503 UNAVAILABLE: model is overloaded")
            options = [("Flight", 8, 9000), ("Train", 9, 4000), ("Bus", 11, 3000)]
            return TransportResearch(
                options=[TransportSuggestion(mode=m, description="x", duration_hours=h, cost_per_person_round_trip=c, pros=[], cons=[]) for m, h, c in options],
                local_transport_advice="Taxis", reasoning="r",
            )
        if schema is StayResearch:
            options = [("Resort", 4500), ("Budget hotel", 2500), ("Homestay", 1200)]
            return StayResearch(
                options=[StaySuggestion(stay_type=t, area="Town centre", why="x", price_per_room_per_night=p, amenities=[], pros=[], cons=[]) for t, p in options],
                reasoning="r",
            )
        if schema is ItineraryPlan:
            self.itinerary_calls += 1
            self.itinerary_prompts.append(prompt)
            asked = "Critic feedback" in prompt
            return good_plan() if (asked and self.fixes) else bad_plan()
        raise AssertionError(f"unexpected schema {schema}")


@pytest.fixture
def run(monkeypatch):
    def _run(request, fake_gemini=None, destination=fake_destination_agent):
        fake = fake_gemini or FakeGemini()
        monkeypatch.setattr(workflow, "destination_agent", destination)
        monkeypatch.setattr(workflow, "weather_agent", fake_weather_agent)
        monkeypatch.setattr(workflow, "places_lookup", fake_places_lookup)
        for module in (transport, accommodation, itinerary):
            monkeypatch.setattr(module, "generate_structured", fake)
        monkeypatch.setattr(transport, "geocode", lambda q: {"latitude": 13.08, "longitude": 80.27, "display_name": q})
        monkeypatch.setattr(
            transport, "get_route",
            lambda *a: RouteResult(distance_km=480, duration_hours=8.5, source="osrm", data_quality="routed", note="fake"),
        )
        graph = workflow.build_graph()
        state = graph.invoke(
            {"request": request, "agent_log": [], "revision_count": 0, "feedback": {}},
            config={"recursion_limit": 50},
        )
        return state, fake

    return _run


def test_critic_sends_plan_back_then_approves(run):
    state, fake = run(make_request())
    assert fake.itinerary_calls == 2  # first draft + one revision
    assert state["revision_count"] == 1
    assert state["final_status"] == "approved"
    assert state["critic"].approved
    assert state["budget"].total_estimated <= state["budget"].total_budget
    assert len(state["itinerary"]) == 4
    budget_logs = [e for e in state["agent_log"] if e.agent == "Budget Optimization" and e.status == "completed"]
    assert "OVER BUDGET" in budget_logs[0].message  # the first draft was too expensive
    assert "OVER BUDGET" not in budget_logs[1].message  # the revision fixed it


def test_critic_requests_fixes_for_the_right_reasons(run):
    state, _ = run(make_request())
    first_feedback_logs = [e for e in state["agent_log"] if e.agent == "Travel Critic"]
    assert len(first_feedback_logs) == 2
    assert "revision 1" in first_feedback_logs[0].message
    assert first_feedback_logs[1].status == "completed"


def test_stops_after_max_revisions(run):
    state, fake = run(make_request(), FakeGemini(fixes_when_asked=False))
    assert state["revision_count"] == 2
    assert fake.itinerary_calls == 3
    assert state["final_status"] == "needs_attention"
    assert state["summary"]["open_issues"]


def test_impossible_budget_is_not_looped(run):
    state, fake = run(make_request(budget=5000))
    # The schedule problems are fixed in one revision. The budget problem cannot be fixed by any agent,
    # so the Critic stops instead of looping and reports it to the user.
    assert state["revision_count"] == 1
    assert fake.itinerary_calls == 2
    assert state["final_status"] == "needs_attention"
    assert state["budget"].suggestions
    assert any("cheapest" in m for m in state["summary"]["open_issues"])


def test_budget_agent_switches_to_cheaper_options_when_needed(run):
    state, _ = run(make_request(budget=45000))
    budget = state["budget"]
    assert budget.selected_transport_index != 0 or budget.selected_stay_index != 0
    assert budget.optimisations


def test_no_destinations_skips_to_finalize(run):
    state, fake = run(make_request(), destination=fake_empty_destination_agent)
    assert state["final_status"] == "failed"
    assert fake.itinerary_calls == 0


def test_parallel_agents_both_run_once_before_itinerary(run):
    state, fake = run(make_request())
    names = [e.agent for e in state["agent_log"] if e.status == "completed"]
    assert names.count("Transportation") == 1
    assert names.count("Accommodation") == 1
    assert names.index("Transportation") < names.index("Itinerary Planning")
    assert names.index("Accommodation") < names.index("Itinerary Planning")


def test_real_places_and_road_route_reach_the_agents(run):
    state, fake = run(make_request())
    assert "Eravikulam National Park" in fake.itinerary_prompts[0]
    assert state["places"]["lodging"][0].name == "Tea Valley Inn"
    assert state["road_route"].source == "osrm"


def test_critic_retries_transport_after_a_temporary_ai_failure(run):
    state, fake = run(make_request(), FakeGemini(transport_failures=1))
    transport_logs = [e for e in state["agent_log"] if e.agent == "Transportation"]
    assert any(e.status == "failed" for e in transport_logs)  # the outage really happened
    assert any(e.status == "completed" for e in transport_logs)  # and the agent was asked again
    assert state["budget"].incomplete == []
    assert state["budget"].transport > 0
    assert state["final_status"] == "approved"


def test_plan_is_not_approved_when_transport_never_recovers(run):
    state, fake = run(make_request(), FakeGemini(transport_failures=99))
    assert state["final_status"] == "needs_attention"
    assert state["revision_count"] == 2
    assert any("Transport options are missing" in m for m in state["summary"]["open_issues"])
