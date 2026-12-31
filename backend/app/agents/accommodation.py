
import time

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import StayOption, StayResearch
from app.services.budget_math import nights, rooms
from app.services.gemini import GeminiError, generate_structured

NAME = "Accommodation"

SYSTEM = """You are the Accommodation Agent in a multi-agent travel planning system.
Recommend the TYPE of place to stay and the AREA, not specific properties.
Rules:
- Never name a specific hotel, hostel or resort and never claim availability or live prices.
- price_per_room_per_night is a rough estimate in the traveller's currency.
- Order the options from best overall fit to worst fit for the traveller's preference and budget.
- Include at least one clearly cheaper option. Give 3 options."""


def accommodation_agent(state: TripState) -> dict:
    started = time.monotonic()
    req = state["request"]
    dest = state["selected_destination"]
    feedback = state.get("feedback", {}).get("accommodation", [])
    logs = [
        log_entry(
            NAME,
            "started",
            f"Finding stay options in {dest.name}"
        )
    ]

    n, r = nights(req), rooms(req)
    cap = req.budget * 0.35 / max(n * r, 1)

    prompt = f"""Destination: {dest.name}, {dest.country}
Nights: {n}
Travellers: {req.travellers} (about {r} room(s))
Accommodation preference: {req.accommodation_pref}
Total trip budget: {req.budget:,.0f} {req.currency}
Keep the preferred option at or below about {cap:,.0f} {req.currency} per room per night.
Interests: {", ".join(req.interests) or "none specified"}
Special requirements: {req.special_requirements or "none"}
"""

    if feedback:
        prompt += (
            "\nCritic feedback to fix in this revision:\n"
            + "\n".join(f"- {m}" for m in feedback)
        )

    try:
        research = generate_structured(
            prompt,
            StayResearch,
            system=SYSTEM
        )

        options = []

        for o in research.options[:3]:
            o.price_per_room_per_night = max(
                0.0,
                o.price_per_room_per_night
            )
            options.append(StayOption(**o.model_dump()))

        if not options:
            raise GeminiError("Gemini returned no stay options")

    except GeminiError as exc:
        logs.append(
            log_entry(
                NAME,
                "failed",
                f"Accommodation research unavailable: {exc}",
                "gemini",
                started
            )
        )

        return {
            "stay_options": [],
            "selected_stay_index": 0,
            "agent_log": logs,
        }

    logs.append(
        log_entry(
            NAME,
            "completed",
            (
                f"Found {len(options)} stay option(s), "
                f"best fit: {options[0].stay_type} "
                f"in {options[0].area}"
            ),
            "gemini",
            started
        )
    )

    return {
        "stay_options": options,
        "stay_notes": research.reasoning,
        "selected_stay_index": 0,
        "agent_log": logs,
    }
