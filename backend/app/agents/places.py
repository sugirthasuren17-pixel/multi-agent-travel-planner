import time

from app.agents.common import log_entry
from app.graph.state import TripState
from app.services.http import ServiceError
from app.services.places import find_places

NAME = "Places Lookup"


def places_lookup(state: TripState) -> dict:
    """A data-gathering step (no AI): real attractions and lodging near the destination from OpenStreetMap."""
    started = time.monotonic()
    dest = state["selected_destination"]
    result: dict[str, list] = {"attractions": [], "lodging": []}

    if dest.latitude is None or dest.longitude is None:
        return {"places": result, "agent_log": [log_entry(NAME, "fallback", f"No coordinates for {dest.name}, place lookup skipped")]}

    logs = []
    for kind in ("attractions", "lodging"):
        try:
            result[kind] = find_places(dest.latitude, dest.longitude, kind)
        except ServiceError as exc:
            logs.append(log_entry(NAME, "fallback", f"Could not load {kind} from OpenStreetMap: {exc}", "overpass"))

    logs.append(
        log_entry(
            NAME, "completed",
            f"Found {len(result['attractions'])} attraction(s) and {len(result['lodging'])} lodging place(s) near {dest.name}",
            "openstreetmap-overpass", started,
        )
    )
    return {"places": result, "agent_log": logs}
