
"""Fetches real attractions and lodging from OpenStreetMap."""

import re
import time

from app.config import settings
from app.schemas.trip import Place
from app.services import cache, http
from app.services.geo import haversine_km
from app.services.http import ServiceError

PLACES_TTL = 7 * 86400
DOWN_TTL = 300
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

FILTERS = {
    "attractions": '["tourism"~"^(attraction|viewpoint|museum|gallery|zoo|theme_park)$"]["name"]',
    "lodging": '["tourism"~"^(hotel|hostel|guest_house|apartment|motel)$"]["name"]',
}

LODGING_TYPES = {"hotel", "hostel", "guest_house", "apartment", "motel"}

GENERIC_NAMES = {
    "viewpoint",
    "waterfall",
    "museum",
    "hotel",
    "resort",
    "tea plantation",
    "tourist attraction",
    "attraction",
    "road",
    "national park road",
    "tourist road",
}

ROAD_NAME_PATTERN = re.compile(
    r"\b(road|highway|street|lane|bypass|junction|route)\b",
    re.IGNORECASE,
)


def _is_valid_attraction_name(name: str) -> bool:
    """Reject empty, generic and road-related attraction names."""
    cleaned = " ".join(name.lower().strip().split())

    if not cleaned or cleaned in GENERIC_NAMES:
        return False

    if ROAD_NAME_PATTERN.search(cleaned):
        return False

    if len(cleaned) < 3:
        return False

    return True


def _servers() -> list[str]:
    return [u.strip() for u in settings.overpass_urls.split(",") if u.strip()]


def _build_query(lat: float, lon: float, radius_m: int, limit: int) -> str:
    """One request for both kinds. Only nodes and ways."""
    area = f"(around:{radius_m},{lat},{lon})"
    blocks = []

    for name, tag_filter in FILTERS.items():
        blocks.append(
            f"(node{tag_filter}{area};way{tag_filter}{area};)->.{name[:1]};"
        )

    outputs = "".join(
        f".{name[:1]} out center {limit};" for name in FILTERS
    )

    return "[out:json][timeout:20];" + "".join(blocks) + outputs


def _parse(data: dict, limit: int) -> dict[str, list[Place]]:
    result: dict[str, list[Place]] = {
        "attractions": [],
        "lodging": [],
    }

    seen: dict[str, set[str]] = {
        "attractions": set(),
        "lodging": set(),
    }

    for element in data.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name")
        point = element if "lat" in element else element.get("center", {})

        if not name or "lat" not in point or "lon" not in point:
            continue

        kind = (
            "lodging"
            if tags.get("tourism") in LODGING_TYPES
            else "attractions"
        )

        if kind == "attractions" and not _is_valid_attraction_name(name):
            continue

        normalised_name = " ".join(name.lower().split())

        if normalised_name in seen[kind] or len(result[kind]) >= limit:
            continue

        seen[kind].add(normalised_name)

        result[kind].append(
            Place(
                name=name.strip(),
                category=tags.get("tourism") or tags.get("historic") or "place",
                latitude=point["lat"],
                longitude=point["lon"],
            )
        )

    return result


def _nominatim_fallback(
    lat: float,
    lon: float,
    radius_m: int,
    limit: int,
) -> dict[str, list[Place]]:
    """Best-effort coordinate lookup via Nominatim."""
    headers = {
        "User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"
    }

    max_km = max((radius_m / 1000.0) * 2.5, 30.0)
    delta = max(max_km / 111.0, 0.25)
    viewbox = f"{lon - delta},{lat + delta},{lon + delta},{lat - delta}"

    queries_by_kind = {
        "attractions": [
            ("tourist attraction", "attraction"),
            ("viewpoint", "viewpoint"),
            ("waterfall", "attraction"),
            ("tea plantation", "attraction"),
            ("museum", "museum"),
        ],
        "lodging": [
            ("hotel", "hotel"),
            ("resort", "hotel"),
        ],
    }

    result: dict[str, list[Place]] = {
        "attractions": [],
        "lodging": [],
    }

    seen: dict[str, set[str]] = {
        "attractions": set(),
        "lodging": set(),
    }

    # Bound total fallback work so a slow public geocoder
    # cannot hold the trip-planning workflow indefinitely.
    deadline = time.monotonic() + 15.0

    for kind, query_list in queries_by_kind.items():
        for query, category in query_list:
            if len(result[kind]) >= limit or time.monotonic() >= deadline:
                break

            try:
                items = http.request_json(
                    "GET",
                    NOMINATIM_URL,
                    service="nominatim",
                    headers=headers,
                    timeout=5.0,
                    retries=1,
                    params={
                        "q": query,
                        "format": "jsonv2",
                        "limit": min(limit, 10),
                        "viewbox": viewbox,
                        "bounded": 1,
                    },
                )
            except ServiceError:
                continue

            if not isinstance(items, list):
                continue

            for item in items:
                raw_name = (
                    item.get("display_name") or ""
                ).split(",")[0].strip()

                lat_s = item.get("lat")
                lon_s = item.get("lon")

                if not raw_name or lat_s is None or lon_s is None:
                    continue

                if kind == "attractions" and not _is_valid_attraction_name(raw_name):
                    continue

                lower_name = " ".join(raw_name.lower().split())

                if (
                    lower_name in seen[kind]
                    or len(result[kind]) >= limit
                ):
                    continue

                try:
                    p_lat = float(lat_s)
                    p_lon = float(lon_s)
                except (TypeError, ValueError):
                    continue

                if haversine_km(lat, lon, p_lat, p_lon) > max_km:
                    continue

                seen[kind].add(lower_name)

                result[kind].append(
                    Place(
                        name=raw_name,
                        category=item.get("type") or category,
                        latitude=p_lat,
                        longitude=p_lon,
                    )
                )

    return result


def find_all_places(
    lat: float,
    lon: float,
    radius_m: int = 8000,
    limit: int = 25,
) -> dict[str, list[Place]]:
    """Get attractions and lodging from Overpass, with Nominatim fallback."""

    key = f"{lat:.3f},{lon:.3f},{radius_m},{limit}"

    cached = cache.get("overpass", key)

    if cached is not cache.MISS:
        parsed = {
            kind: [Place.model_validate(p) for p in items]
            for kind, items in cached.items()
        }

        if parsed.get("attractions") or parsed.get("lodging"):
            return parsed

    # Stop repeated requests while all Overpass servers are in cooldown.
    if cache.get("overpass_down", key) is not cache.MISS:
        raise ServiceError(
            "overpass: skipping server requests (cooldown active)"
        )

    headers = {
        "User-Agent": f"TravelPlannerStudentProject/0.1 ({settings.app_contact})"
    }

    query = _build_query(lat, lon, radius_m, limit)
    failures = []

    for url in _servers():
        try:
            data = http.request_json(
                "POST",
                url,
                service="overpass",
                headers=headers,
                timeout=10.0,
                retries=1,
                data={"data": query},
            )

        except ServiceError as exc:
            failures.append(str(exc))
            continue

        result = _parse(data, limit)

        if result["attractions"] or result["lodging"]:
            cache.put(
                "overpass",
                key,
                {
                    k: [p.model_dump() for p in v]
                    for k, v in result.items()
                },
                PLACES_TTL,
            )
            return result

        break

    # Remember that all Overpass servers failed.
    cache.put("overpass_down", key, True, DOWN_TTL)

    # Try Nominatim as a fallback.
    fallback = _nominatim_fallback(lat, lon, radius_m, limit)

    if fallback["attractions"] or fallback["lodging"]:
        cache.put(
            "overpass",
            key,
            {
                k: [p.model_dump() for p in v]
                for k, v in fallback.items()
            },
            3600,
        )
        return fallback

    raise ServiceError(
        f"overpass: all {len(failures)} server(s) failed "
        f"({failures[-1] if failures else 'no servers configured'})"
    )


def find_places(
    lat: float,
    lon: float,
    kind: str,
    radius_m: int = 8000,
    limit: int = 25,
) -> list[Place]:
    if kind not in FILTERS:
        raise ValueError(f"kind must be one of {list(FILTERS)}")

    return find_all_places(lat, lon, radius_m, limit)[kind]
