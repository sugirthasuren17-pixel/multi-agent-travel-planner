import threading
import time

from app.config import settings
from app.services import cache, http
from app.services.http import ServiceError

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
FOUND_TTL = 30 * 86400
NOT_FOUND_TTL = 86400

_lock = threading.Lock()
_last_call = 0.0
_sleep = time.sleep


def geocode(query: str) -> dict | None:
    """Look up coordinates on OpenStreetMap. Cached, and paced to Nominatim's 1 request/second policy."""
    global _last_call
    key = query.strip().lower()
    cached = cache.get("nominatim", key)
    if cached is not cache.MISS:
        return cached

    headers = {"User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"}
    # Reserve a rate-limit slot under the lock, then wait without blocking
    # other workers from scheduling their own requests.
    with _lock:
        now = time.monotonic()
        scheduled = max(now, _last_call + 1.1)
        _last_call = scheduled
        wait = scheduled - now
    if wait > 0:
        _sleep(wait)

    try:
        results = http.request_json(
            "GET", NOMINATIM_URL, service="nominatim", headers=headers,
            params={"q": query, "format": "jsonv2", "limit": 1},
            timeout=6.0, retries=1,
        )
    except ServiceError:
        return None  # failures are not cached, so the next run tries again

    if not results:
        cache.put("nominatim", key, None, NOT_FOUND_TTL)
        return None

    top = results[0]
    found = {
        "latitude": float(top["lat"]),
        "longitude": float(top["lon"]),
        "display_name": top.get("display_name", query),
    }
    cache.put("nominatim", key, found, FOUND_TTL)
    return found
