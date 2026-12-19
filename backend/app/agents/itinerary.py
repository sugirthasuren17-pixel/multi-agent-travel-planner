import time
from datetime import timedelta

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import ItineraryDay, ItineraryPlan
from app.services.budget_math import flexible_allowance
from app.services.gemini import GeminiError, generate_structured

NAME = "Itinerary Planning"

SYSTEM = """You are the Itinerary Planning Agent in a multi-agent travel planning system.
Build a realistic day-by-day plan.
Rules:
- Produce exactly the number of days requested, numbered from 1.
- Use time_slot values: morning, afternoon, evening. At most 4 activities per day.
- Group nearby attractions on the same day. travel_minutes_from_previous is 0 for the first activity of a day.
- Keep each day under 11 hours of activities plus travel. Leave room to rest.
- Day 1 starts after the traveller arrives, so keep it light. The last day should end in time for departure.
- On days with heavy rain or storms, make most activities indoor (indoor = true).
- Cover the traveller's interests, using them as tags. Include lesser-known attractions when provided.
- cost_per_person uses the traveller's currency. Use 0 for free activities.
- food_cost_per_person is the whole day's food. local_transport_cost_total covers all travellers for the day.
- Stay inside the spending limit you are given. All costs are estimates."""


def _weather_by_date(state: TripState, destination: str) -> dict:
    for report in state.get("weather", []):
        if report.destination == destination:
            return {d.day: d for d in report.daily}
    return {}


def itinerary_agent(state: TripState) -> dict:
    started = time.monotonic()
    req = state["request"]
    dest = state["selected_destination"]
    feedback = state.get("feedback", {}).get("itinerary", [])
    transports = state.get("transport_options", [])
    stays = state.get("stay_options", [])
    logs = [log_entry(NAME, "started", f"Planning {req.duration_days} day(s) in {dest.name}")]

    allowance = flexible_allowance(req, transports, stays)
    per_person_per_day = allowance / (req.travellers * req.duration_days)
    weather = _weather_by_date(state, dest.name)

    weather_lines = []
    for day_index in range(req.duration_days):
        day = req.start_date + timedelta(days=day_index)
        w = weather.get(day)
        if w:
            weather_lines.append(f"Day {day_index + 1} ({day}): {w.condition}, high {w.temp_max_c}°C, rain {w.rain_mm} mm")

    real = [p.name for p in state.get("places", {}).get("attractions", [])][:15]
    places_line = ", ".join(real) if real else "none available"

    arrival = f"{transports[0].duration_hours:.1f} hours travel by {transports[0].mode}" if transports else "unknown travel time"
    prompt = f"""Destination: {dest.name}, {dest.country}
Days: {req.duration_days} (starting {req.start_date})
Travellers: {req.travellers}
Interests: {", ".join(req.interests) or "general sightseeing"}
Special requirements: {req.special_requirements or "none"}
Arrival: {arrival} each way
Top attractions: {", ".join(dest.top_attractions) or "none listed"}
Lesser-known attractions: {", ".join(dest.hidden_gems) or "none listed"}
Real places near the destination (from OpenStreetMap, prefer these when relevant, never invent attractions): {places_line}
Weather by day:
{chr(10).join(weather_lines) or "not available"}

Spending limit: food + activities + local transport together must stay under
{allowance:,.0f} {req.currency} for all {req.travellers} traveller(s),
roughly {per_person_per_day:,.0f} {req.currency} per person per day.
"""
    if feedback:
        prompt += "\nCritic feedback to fix in this revision:\n" + "\n".join(f"- {m}" for m in feedback)
        logs.append(log_entry(NAME, "started", "Revising the itinerary after Critic feedback"))

    try:
        plan = generate_structured(prompt, ItineraryPlan, system=SYSTEM)
    except GeminiError as exc:
        logs.append(log_entry(NAME, "failed", f"Itinerary generation failed: {exc}", "gemini", started))
        return {"itinerary": [], "agent_log": logs}

    days = []
    for i, suggestion in enumerate(plan.days[: req.duration_days]):
        for a in suggestion.activities:  # guard against bad AI numbers
            a.cost_per_person = max(0.0, a.cost_per_person)
            a.duration_hours = max(0.0, a.duration_hours)
            a.travel_minutes_from_previous = max(0, a.travel_minutes_from_previous)
        suggestion.food_cost_per_person = max(0.0, suggestion.food_cost_per_person)
        suggestion.local_transport_cost_total = max(0.0, suggestion.local_transport_cost_total)
        suggestion.day_number = i + 1

        day = req.start_date + timedelta(days=i)
        w = weather.get(day)
        note = f"{w.condition}, {w.rain_mm} mm rain" if w else ""
        days.append(ItineraryDay(**suggestion.model_dump(), day_date=day, weather_note=note))

    logs.append(log_entry(NAME, "completed", f"Built {len(days)} day(s) with {sum(len(d.activities) for d in days)} activities", "gemini", started))
    return {"itinerary": days, "itinerary_notes": plan.notes, "agent_log": logs}
