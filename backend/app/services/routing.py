import threading
import time

from app.config import settings
from app.schemas.map import RouteLeg, RouteLine
from app.schemas.trip import RouteResult
from app.services import cache, http
from app.services.geo import haversine_km
from app.services.http import ServiceError

ROUTE_TTL = 30 * 86400
ROAD_FACTOR = 1.3  # roads are usually longer than the straight line
ASSUMED_SPEED_KMH = 50
CITY_SPEED_KMH = 25
MIN_INTERVAL_SECONDS = 1.0  # the public OSRM server asks for at most about 1 request per second

_lock = threading.Lock()
_last_call = 0.0
_sleep = time.sleep


def _pace() -> None:
    global _last_call
    # Reserve a paced request slot without sleeping while holding the lock.
    with _lock:
        now = time.monotonic()
        scheduled = max(now, _last_call + MIN_INTERVAL_SECONDS)
        _last_call = scheduled
        wait = scheduled - now
    if wait > 0:
        _sleep(wait)


def get_route(lat1: float, lon1: float, lat2: float, lon2: float) -> RouteResult:
    """Real driving route from OSRM. Falls back to a clearly labelled estimate if OSRM cannot answer."""
    key = f"{lat1:.3f},{lon1:.3f}->{lat2:.3f},{lon2:.3f}"
    cached = cache.get("osrm", key)
    if cached is not cache.MISS:
        return RouteResult.model_validate(cached)

    url = f"{settings.osrm_base_url}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}"
    headers = {"User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"}
    _pace()
    try:
        data = http.request_json(
            "GET", url, service="osrm", params={"overview": "false"},
            headers=headers, timeout=8.0, retries=1,
        )
        if data.get("code") != "Ok":
            raise KeyError(data.get("code"))
        route = data["routes"][0]
        result = RouteResult(
            distance_km=round(route["distance"] / 1000, 1),
            duration_hours=round(route["duration"] / 3600, 2),
            source="osrm",
            data_quality="routed",
            note="Road route from OSRM. Typical driving time, no live traffic.",
        )
        cache.put("osrm", key, result.model_dump(), ROUTE_TTL)
        return result
    except (ServiceError, KeyError, IndexError, TypeError):
        km = haversine_km(lat1, lon1, lat2, lon2) * ROAD_FACTOR
        return RouteResult(
            distance_km=round(km, 1),
            duration_hours=round(km / ASSUMED_SPEED_KMH, 2),
            source="straight-line-estimate",
            data_quality="estimate",
            note="No road route available (OSRM unreachable or no driving route, for example across water). Rough estimate only.",
        )


def _estimate_line(points: list[tuple[float, float]]) -> RouteLine:
    legs = []
    for (lat1, lon1), (lat2, lon2) in zip(points, points[1:]):
        km = haversine_km(lat1, lon1, lat2, lon2) * ROAD_FACTOR
        speed = ASSUMED_SPEED_KMH if km > 40 else CITY_SPEED_KMH
        legs.append(RouteLeg(distance_km=round(km, 1), duration_min=round(km / speed * 60)))
    return RouteLine(
        coordinates=[[lat, lon] for lat, lon in points],
        distance_km=round(sum(l.distance_km for l in legs), 1),
        duration_min=round(sum(l.duration_min for l in legs)),
        legs=legs,
        source="straight-line-estimate",
        data_quality="estimate",
        note="Straight lines between stops with rough distances. A road route was not available.",
    )


def get_route_line(points: list[tuple[float, float]]) -> RouteLine:
    """A drawable road route through the given (latitude, longitude) points, in order.
    Real geometry from OSRM, or clearly labelled straight lines if OSRM cannot answer."""
    key = ";".join(f"{lat:.4f},{lon:.4f}" for lat, lon in points)
    cached = cache.get("osrm-line", key)
    if cached is not cache.MISS:
        return RouteLine.model_validate(cached)

    path = ";".join(f"{lon},{lat}" for lat, lon in points)  # OSRM wants longitude first
    headers = {"User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"}
    _pace()
    try:
        data = http.request_json(
            "GET", f"{settings.osrm_base_url}/route/v1/driving/{path}", service="osrm", headers=headers,
            params={"overview": "simplified", "geometries": "geojson", "steps": "false"},
        )
        if data.get("code") != "Ok":
            raise KeyError(data.get("code"))
        route = data["routes"][0]
        legs = [RouteLeg(distance_km=round(l["distance"] / 1000, 1), duration_min=round(l["duration"] / 60)) for l in route["legs"]]
        line = RouteLine(
            coordinates=[[round(lat, 5), round(lon, 5)] for lon, lat in route["geometry"]["coordinates"]],
            distance_km=round(route["distance"] / 1000, 1),
            duration_min=round(route["duration"] / 60),
            legs=legs,
            source="osrm",
            data_quality="routed",
            note="Road route from OSRM (driving, no live traffic).",
        )
        cache.put("osrm-line", key, line.model_dump(), ROUTE_TTL)
        return line
    except (ServiceError, KeyError, IndexError, TypeError):
        return _estimate_line(points)
