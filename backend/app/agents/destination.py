import time

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import Destination, DestinationResearch, DestinationSuggestion, TripRequest
from app.services.gemini import GeminiError, generate_structured
from app.services.geocoding import geocode

NAME = "Destination Research"

SYSTEM = """You are the Destination Research Agent in a multi-agent travel planning system.
Recommend realistic destinations for the traveller's request.
Rules:
- Only suggest places realistically reachable from the origin within the budget and trip length.
- Include hidden gems (lesser-known attractions) for every destination.
- All costs are rough estimates from general knowledge, not live prices. Use the traveller's currency.
- Be honest about drawbacks. Never oversell.
- suitability_score runs from 1 (poor fit) to 10 (excellent fit)."""


def _build_prompt(req: TripRequest) -> str:
    if req.destination:
        task = (
            f"The traveller prefers: {req.destination}. Put that destination first and evaluate it honestly, "
            "then add 2 alternatives worth comparing."
        )
    else:
        task = "No destination is chosen yet. Suggest 3 different destinations that fit best, ranked best first."

    return f"""{task}

Origin: {req.origin}
Dates: {req.start_date} to {req.end_date} ({req.duration_days} days)
Total budget: {req.budget:,.0f} {req.currency} for {req.travellers} traveller(s)
Interests: {", ".join(req.interests) or "no specific interests"}
Accommodation preference: {req.accommodation_pref}
Transport preference: {req.transport_pref}
Special requirements: {req.special_requirements or "none"}

For typical_daily_cost_per_person, give {req.currency} for food, local transport and activities,
excluding accommodation and long-distance transport."""


def destination_agent(state: TripState) -> dict:
    started = time.monotonic()
    req = state["request"]
    logs = [log_entry(NAME, "started", f"Researching destinations from {req.origin}")]
    reasoning = ""

    try:
        research = generate_structured(_build_prompt(req), DestinationResearch, system=SYSTEM)
        suggestions = research.suggestions[:3]
        if not suggestions:
            raise GeminiError("Gemini returned no destinations")
        reasoning = research.reasoning
        quality = "ai_estimate"
        logs.append(log_entry(NAME, "completed", f"Found {len(suggestions)} destination(s)", "gemini", started))

    except GeminiError as exc:
        if not req.destination:
            logs.append(log_entry(NAME, "failed", f"AI research failed and no destination was given: {exc}", "gemini", started))
            return {"destinations": [], "agent_log": logs}

        # Fallback: keep the user's own choice so the rest of the workflow can continue.
        suggestions = [
            DestinationSuggestion(
                name=req.destination,
                country="Unknown",
                region="",
                why_it_fits="Chosen by the traveller. AI research was unavailable, so no analysis was generated.",
                top_attractions=[],
                hidden_gems=[],
                best_for=[],
                typical_daily_cost_per_person=0,
                suitability_score=0,
                drawbacks=[],
            )
        ]
        quality = "fallback"
        logs.append(log_entry(NAME, "fallback", f"AI research unavailable, using your chosen destination only: {exc}", "gemini", started))

    destinations = []
    for suggestion in suggestions:
        dest = Destination(**suggestion.model_dump(), data_quality=quality)
        dest.suitability_score = max(0, min(10, dest.suitability_score))  # guard against bad AI values

        query = f"{suggestion.name}, {suggestion.country}" if suggestion.country != "Unknown" else suggestion.name
        geo = geocode(query)
        if geo:
            dest.latitude = geo["latitude"]
            dest.longitude = geo["longitude"]
            dest.display_name = geo["display_name"]
            dest.geocode_source = "openstreetmap-nominatim"
        else:
            logs.append(log_entry(NAME, "fallback", f"Could not find coordinates for {suggestion.name}", "nominatim"))
        destinations.append(dest)

    return {"destinations": destinations, "research_reasoning": reasoning, "agent_log": logs}