import time

from app.agents.common import log_entry
from app.graph.state import TripState
from app.services.http import ServiceError
from app.services.places import find_all_places

NAME = "Places Lookup"


def places_lookup(state: TripState) -> dict:
    """A data-gathering step (no AI): real attractions and lodging near the destination from OpenStreetMap."""
    started = time.monotonic()
    dest = state["selected_destination"]
    empty: dict[str, list] = {"attractions": [], "lodging": []}

    if dest.latitude is None or dest.longitude is None:
        return {"places": empty, "agent_log": [log_entry(NAME, "fallback", f"No coordinates for {dest.name}, place lookup skipped")]}

    try:
        result = find_all_places(dest.latitude, dest.longitude)
    except ServiceError as exc:
        message = f"OpenStreetMap places unavailable, continuing without real place data: {exc}"
        return {"places": empty, "agent_log": [log_entry(NAME, "fallback", message, "overpass", started)]}

    message = f"Found {len(result['attractions'])} attraction(s) and {len(result['lodging'])} lodging place(s) near {dest.name}"
    return {"places": result, "agent_log": [log_entry(NAME, "completed", message, "openstreetmap-overpass", started)]}
