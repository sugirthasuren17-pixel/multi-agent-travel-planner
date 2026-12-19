import time

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import TransportOption, TransportResearch
from app.services.geo import haversine_km
from app.services.gemini import GeminiError, generate_structured
from app.services.geocoding import geocode
from app.services.routing import get_route

NAME = "Transportation"

SYSTEM = """You are the Transportation Agent in a multi-agent travel planning system.
Compare realistic ways to travel between the origin and the destination.
Rules:
- Only list modes that actually exist for this route. Do not invent services.
- duration_hours is door to door. cost_per_person_round_trip uses the traveller's currency.
- All costs are rough estimates from general knowledge, not live fares.
- Order the options from best overall fit to worst fit for the traveller's preference, time and budget.
- Give 2 or 3 options."""


def transport_agent(state: TripState) -> dict:
    started = time.monotonic()
    req = state["request"]
    dest = state["selected_destination"]
    feedback = state.get("feedback", {}).get("transport", [])
    logs = [log_entry(NAME, "started", f"Comparing transport from {req.origin} to {dest.name}")]

    distance_text = "unknown"
    road_route = None
    origin_geo = geocode(req.origin)
    if origin_geo and dest.latitude is not None and dest.longitude is not None:
        km = haversine_km(origin_geo["latitude"], origin_geo["longitude"], dest.latitude, dest.longitude)
        road_route = get_route(origin_geo["latitude"], origin_geo["longitude"], dest.latitude, dest.longitude)
        distance_text = (
            f"about {km:,.0f} km in a straight line; by road about {road_route.distance_km:,.0f} km "
            f"and {road_route.duration_hours:.1f} hours of driving ({road_route.data_quality}: {road_route.note})"
        )

    prompt = f"""Origin: {req.origin}
Destination: {dest.name}, {dest.country}
Distance: {distance_text}
Travel dates: {req.start_date} to {req.end_date} ({req.duration_days} days)
Travellers: {req.travellers}
Transport preference: {req.transport_pref}
Total trip budget: {req.budget:,.0f} {req.currency}
Special requirements: {req.special_requirements or "none"}
"""
    if feedback:
        prompt += "\nCritic feedback to fix in this revision:\n" + "\n".join(f"- {m}" for m in feedback)
        logs.append(log_entry(NAME, "started", "Revising transport options after Critic feedback"))
    prompt += "\nAlso give short advice on getting around locally at the destination."

    try:
        research = generate_structured(prompt, TransportResearch, system=SYSTEM)
        options = []
        for o in research.options[:3]:
            o.duration_hours = max(0.0, o.duration_hours)
            o.cost_per_person_round_trip = max(0.0, o.cost_per_person_round_trip)
            options.append(TransportOption(**o.model_dump()))
        if not options:
            raise GeminiError("Gemini returned no transport options")
    except GeminiError as exc:
        logs.append(log_entry(NAME, "failed", f"Transport research unavailable: {exc}", "gemini", started))
        return {"transport_options": [], "selected_transport_index": 0, "road_route": road_route, "agent_log": logs}

    logs.append(log_entry(NAME, "completed", f"Compared {len(options)} option(s), best fit: {options[0].mode}", "gemini + openstreetmap + osrm", started))
    return {
        "transport_options": options,
        "transport_notes": f"{research.reasoning} Local travel: {research.local_transport_advice}",
        "selected_transport_index": 0,
        "road_route": road_route,
        "agent_log": logs,
    }
