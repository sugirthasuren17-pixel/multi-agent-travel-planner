"""Quick live checks of every external service. Used by check_apis.py and GET /dev/api-status."""
import time
from datetime import date, timedelta

from pydantic import BaseModel

from app.services import cache
from app.services.gemini import generate_structured
from app.services.geocoding import geocode
from app.services.places import find_places
from app.services.routing import get_route
from app.services.weather import fetch_weather


class _Ping(BaseModel):
    reply: str


def _check(name: str, fn) -> dict:
    started = time.monotonic()
    try:
        detail = fn()
        return {"service": name, "ok": True, "ms": int((time.monotonic() - started) * 1000), "detail": detail}
    except Exception as exc:  # a diagnostic must report problems, not raise them
        return {"service": name, "ok": False, "ms": int((time.monotonic() - started) * 1000), "detail": str(exc)[:200]}


def _nominatim() -> str:
    found = geocode("Chennai, India")
    if not found:
        raise RuntimeError("no result")
    return found["display_name"][:60]


def _open_meteo() -> str:
    today = date.today()
    report = fetch_weather("Chennai", 13.08, 80.27, today, today + timedelta(days=2))
    return f"{report.data_quality}, {len(report.daily)} day(s), avg high {report.avg_max_c} C"


def _osrm() -> str:
    route = get_route(13.08, 80.27, 12.97, 77.59)  # Chennai to Bengaluru
    if route.source != "osrm":
        raise RuntimeError("OSRM unreachable, fell back to an estimate")
    return f"{route.distance_km} km, {route.duration_hours} h"


def _overpass() -> str:
    places = find_places(13.08, 80.27, "attractions", radius_m=3000, limit=5)
    return f"{len(places)} place(s) found"


def _gemini() -> str:
    return generate_structured("Reply with the single word: ok", _Ping).reply[:30]


def run_checks() -> dict:
    checks = [
        _check("Nominatim (geocoding)", _nominatim),
        _check("Open-Meteo (weather)", _open_meteo),
        _check("OSRM (routing)", _osrm),
        _check("Overpass (places)", _overpass),
        _check("Gemini (AI)", _gemini),
    ]
    return {"checks": checks, "usage_since_start": cache.usage_stats()}
