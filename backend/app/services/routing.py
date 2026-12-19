from app.config import settings
from app.schemas.trip import RouteResult
from app.services import cache, http
from app.services.geo import haversine_km
from app.services.http import ServiceError

ROUTE_TTL = 30 * 86400
ROAD_FACTOR = 1.3  # roads are usually longer than the straight line
ASSUMED_SPEED_KMH = 50


def get_route(lat1: float, lon1: float, lat2: float, lon2: float) -> RouteResult:
    """Real driving route from OSRM. Falls back to a clearly labelled estimate if OSRM cannot answer."""
    key = f"{lat1:.3f},{lon1:.3f}->{lat2:.3f},{lon2:.3f}"
    cached = cache.get("osrm", key)
    if cached is not cache.MISS:
        return RouteResult.model_validate(cached)

    url = f"{settings.osrm_base_url}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}"
    headers = {"User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"}
    try:
        data = http.request_json("GET", url, service="osrm", params={"overview": "false"}, headers=headers)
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
