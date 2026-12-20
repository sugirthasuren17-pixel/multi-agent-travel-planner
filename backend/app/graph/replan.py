"""Changing an existing plan: regenerate one day, or change the budget and replan."""
import time
from datetime import timedelta

from app.agents.budget import budget_agent
from app.agents.common import log_entry
from app.agents.critic import MAX_REVISIONS, critic_agent
from app.agents.itinerary import SYSTEM, clean_suggestion, to_day, weather_by_date
from app.agents.orchestrator import orchestrator_finalize
from app.graph.workflow import build_graph
from app.schemas.trip import DaySuggestion
from app.services.budget_math import flexible_allowance
from app.services.gemini import generate_structured
from app.services.itinerary_geo import enrich_itinerary

NAME = "Itinerary Planning"


def merge(state: dict, update: dict) -> dict:
    """Applies an agent's update the same way LangGraph does: log entries are appended, other keys replaced."""
    merged = dict(state)
    for key, value in update.items():
        merged[key] = list(state.get("agent_log", [])) + list(value) if key == "agent_log" else value
    return merged


def regenerate_day(state: dict, day_number: int, instruction: str = "") -> dict:
    """Rewrites a single day, then recalculates the budget and re-runs the Critic. Raises ValueError for a bad day,
    GeminiError if the AI is unavailable (the original plan is left untouched in both cases)."""
    started = time.monotonic()
    req = state["request"]
    dest = state["selected_destination"]
    days = state.get("itinerary", [])
    target = next((d for d in days if d.day_number == day_number), None)
    if target is None:
        raise ValueError(f"Day {day_number} does not exist in this plan (it has {len(days)} day(s)).")

    weather = weather_by_date(state, dest.name)
    w = weather.get(target.day_date)
    attractions = state.get("places", {}).get("attractions", [])

    others = [d for d in days if d.day_number != day_number]
    used_titles = [a.title for d in others for a in d.activities]
    other_spend = sum(
        d.food_cost_per_person * req.travellers + d.local_transport_cost_total + sum(a.cost_per_person for a in d.activities) * req.travellers
        for d in others
    )
    allowance = flexible_allowance(req, state.get("transport_options", []), state.get("stay_options", []))
    day_limit = max(allowance - other_spend, 0.3 * allowance / req.duration_days)

    prompt = f"""Rewrite ONLY day {day_number} of a {req.duration_days}-day trip to {dest.name}, {dest.country}.
Date: {target.day_date}. Weather: {f"{w.condition}, high {w.temp_max_c}°C, rain {w.rain_mm} mm" if w else "not available"}
Travellers: {req.travellers}. Interests: {", ".join(req.interests) or "general sightseeing"}
Traveller instruction for this day: {instruction.strip() or "none, simply produce a better version of this day"}
Activities already used on other days (do not repeat them): {", ".join(used_titles) or "none"}
Real places near the destination (from OpenStreetMap, prefer these): {", ".join(p.name for p in attractions[:15]) or "none available"}
Spending limit for this single day: food + activities + local transport under {day_limit:,.0f} {req.currency} for all travellers.
Return exactly one day, with day_number {day_number}."""

    suggestion = generate_structured(prompt, DaySuggestion, system=SYSTEM)
    new_day = to_day(suggestion, day_number, target.day_date, weather)
    enrich_itinerary([new_day], attractions)

    updated = [new_day if d.day_number == day_number else d for d in days]
    log = log_entry(NAME, "completed", f"Regenerated day {day_number}" + (f" ({instruction.strip()[:60]})" if instruction.strip() else ""), "gemini", started)

    result = merge(state, {"itinerary": updated, "agent_log": [log]})
    result = merge(result, budget_agent(result))
    result["revision_count"] = MAX_REVISIONS  # the Critic reports problems but does not auto-revise a day you chose
    result = merge(result, critic_agent(result))
    result["revision_count"] = 0
    result["feedback"] = {}
    return merge(result, orchestrator_finalize(result))


def change_budget(state: dict, new_budget: float) -> dict:
    """Changes the budget and replans from the budget step. The Critic loop may rewrite the itinerary if needed."""
    req = state["request"].model_copy(update={"budget": new_budget})
    note = log_entry(
        "Orchestrator", "completed",
        f"Budget changed from {state['request'].budget:,.0f} to {new_budget:,.0f} {req.currency}, replanning from the budget step", "rules",
    )
    initial = {**state, "request": req, "revision_count": 0, "feedback": {}, "agent_log": list(state.get("agent_log", [])) + [note]}
    return build_graph(entry="budget_agent").invoke(initial, config={"recursion_limit": 50})
