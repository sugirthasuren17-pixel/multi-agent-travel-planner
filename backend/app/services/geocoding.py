import time

import httpx

from app.config import settings

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_last_call = 0.0
_cache: dict[str, dict | None] = {}


def geocode(query: str) -> dict | None:
    """Look up coordinates on OpenStreetMap. Respects the 1 request/second policy."""
    global _last_call
    if query in _cache:
        return _cache[query]

    wait = 1.1 - (time.monotonic() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()

    headers = {"User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"}
    try:
        response = httpx.get(
            NOMINATIM_URL,
            params={"q": query, "format": "jsonv2", "limit": 1},
            headers=headers,
            timeout=15,
        )
        response.raise_for_status()
        results = response.json()
    except (httpx.HTTPError, ValueError):
        return None

    if not results:
        _cache[query] = None
        return None

    top = results[0]
    found = {
        "latitude": float(top["lat"]),
        "longitude": float(top["lon"]),
        "display_name": top.get("display_name", query),
    }
    _cache[query] = found
    return found