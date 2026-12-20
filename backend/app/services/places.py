from app.config import settings
from app.schemas.trip import Place
from app.services import cache, http
from app.services.http import ServiceError

PLACES_TTL = 7 * 86400
DOWN_TTL = 300  # after every server fails, do not try again for 5 minutes

FILTERS = {
    "attractions": '["tourism"~"^(attraction|viewpoint|museum|gallery|zoo|theme_park)$"]["name"]',
    "lodging": '["tourism"~"^(hotel|hostel|guest_house|apartment|motel)$"]["name"]',
}
LODGING_TYPES = {"hotel", "hostel", "guest_house", "apartment", "motel"}


def _servers() -> list[str]:
    return [u.strip() for u in settings.overpass_urls.split(",") if u.strip()]


def _build_query(lat: float, lon: float, radius_m: int, limit: int) -> str:
    """One request for both kinds. Only nodes and ways (relations are slow and often cause timeouts)."""
    area = f"(around:{radius_m},{lat},{lon})"
    blocks = []
    for name, tag_filter in FILTERS.items():
        blocks.append(f"(node{tag_filter}{area};way{tag_filter}{area};)->.{name[:1]};")
    outputs = "".join(f".{name[:1]} out center {limit};" for name in FILTERS)
    return "[out:json][timeout:20];" + "".join(blocks) + outputs


def _parse(data: dict, limit: int) -> dict[str, list[Place]]:
    result: dict[str, list[Place]] = {"attractions": [], "lodging": []}
    seen: dict[str, set[str]] = {"attractions": set(), "lodging": set()}
    for element in data.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name")
        point = element if "lat" in element else element.get("center", {})
        if not name or "lat" not in point:
            continue
        kind = "lodging" if tags.get("tourism") in LODGING_TYPES else "attractions"
        if name.lower() in seen[kind] or len(result[kind]) >= limit:
            continue
        seen[kind].add(name.lower())
        result[kind].append(
            Place(name=name, category=tags.get("tourism") or tags.get("historic") or "place",
                  latitude=point["lat"], longitude=point["lon"])
        )
    return result


def find_all_places(lat: float, lon: float, radius_m: int = 8000, limit: int = 25) -> dict[str, list[Place]]:
    """Real named attractions and lodging from OpenStreetMap (Overpass). Existence and location only:
    no prices or availability. Tries several public servers because any one of them is often busy."""
    key = f"{lat:.3f},{lon:.3f},{radius_m},{limit}"
    cached = cache.get("overpass", key)
    if cached is not cache.MISS:
        return {kind: [Place.model_validate(p) for p in items] for kind, items in cached.items()}
    if cache.get("overpass_down", key) is not cache.MISS:
        raise ServiceError("overpass: all servers failed a moment ago, skipping for now")

    headers = {"User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"}
    query = _build_query(lat, lon, radius_m, limit)
    failures = []
    for url in _servers():
        try:
            data = http.request_json("POST", url, service="overpass", headers=headers, timeout=30.0, retries=2, data={"data": query})
        except ServiceError as exc:
            failures.append(str(exc))
            continue
        result = _parse(data, limit)
        cache.put("overpass", key, {k: [p.model_dump() for p in v] for k, v in result.items()}, PLACES_TTL)
        return result

    cache.put("overpass_down", key, True, DOWN_TTL)
    raise ServiceError(f"overpass: all {len(failures)} server(s) failed ({failures[-1] if failures else 'none configured'})")


def find_places(lat: float, lon: float, kind: str, radius_m: int = 8000, limit: int = 25) -> list[Place]:
    if kind not in FILTERS:
        raise ValueError(f"kind must be one of {list(FILTERS)}")
    return find_all_places(lat, lon, radius_m, limit)[kind]
