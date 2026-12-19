from app.config import settings
from app.schemas.trip import Place
from app.services import cache, http

PLACES_TTL = 7 * 86400

FILTERS = {
    "lodging": 'nwr["tourism"~"^(hotel|hostel|guest_house|apartment|motel)$"]["name"]',
    "attractions": 'nwr["tourism"~"^(attraction|viewpoint|museum|gallery|zoo|theme_park)$"]["name"]',
}


def _build_query(kind: str, lat: float, lon: float, radius_m: int, limit: int) -> str:
    return f"[out:json][timeout:25];({FILTERS[kind]}(around:{radius_m},{lat},{lon}););out center {limit};"


def find_places(lat: float, lon: float, kind: str, radius_m: int = 10000, limit: int = 25) -> list[Place]:
    """Real named places from OpenStreetMap (Overpass API). Existence and location only: no prices or availability."""
    if kind not in FILTERS:
        raise ValueError(f"kind must be one of {list(FILTERS)}")

    key = f"{kind},{lat:.3f},{lon:.3f},{radius_m},{limit}"
    cached = cache.get("overpass", key)
    if cached is not cache.MISS:
        return [Place.model_validate(p) for p in cached]

    headers = {"User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"}
    data = http.request_json(
        "POST", settings.overpass_url, service="overpass", headers=headers, timeout=40.0,
        data={"data": _build_query(kind, lat, lon, radius_m, limit)},
    )

    places: list[Place] = []
    seen: set[str] = set()
    for element in data.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name")
        point = element if "lat" in element else element.get("center", {})
        if not name or "lat" not in point or name.lower() in seen:
            continue
        seen.add(name.lower())
        places.append(
            Place(
                name=name,
                category=tags.get("tourism") or tags.get("historic") or "place",
                latitude=point["lat"],
                longitude=point["lon"],
            )
        )

    cache.put("overpass", key, [p.model_dump() for p in places], PLACES_TTL)
    return places
