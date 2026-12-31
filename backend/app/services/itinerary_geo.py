"""Makes the itinerary geographic: matches activities to real places, reorders days to cut travel,
and replaces AI-guessed travel times with times computed from real coordinates. No AI involved."""
import re
from difflib import SequenceMatcher
from itertools import permutations, product

from app.schemas.trip import Activity, ItineraryDay, Place
from app.services.geo import haversine_km
from app.services.routing import get_route

SLOT_ORDER = {"morning": 0, "afternoon": 1, "evening": 2}
CITY_SPEED_KMH = 25
ROAD_FACTOR = 1.3
BUFFER_MINUTES = 5
MIN_NAME_LENGTH = 5
MATCH_THRESHOLD = 0.55
MAX_COMBINATIONS = 5000

STOPWORDS = {
    "a", "an", "and", "at", "by", "day", "evening", "explore", "for", "from",
    "in", "morning", "afternoon", "of", "on", "the", "to", "tour", "visit",
    "walk", "with", "stroll", "view", "viewpoint", "park", "garden", "museum",
    "bridge", "road", "path", "memorial", "centre", "center", "library",
}


def _slot(activity: Activity) -> int:
    return SLOT_ORDER.get(activity.time_slot.lower(), 1)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) >= 3 and w not in STOPWORDS}


def match_place(title: str, places: list[Place]) -> Place | None:
    """Finds the real OpenStreetMap place an activity title refers to, or None."""
    t = title.lower().strip()
    t_tokens = _tokens(t)
    best: Place | None = None
    best_score = 0.0
    for place in places:
        name = place.name.lower().strip()
        shorter = min(len(t), len(name))
        if shorter >= MIN_NAME_LENGTH and (name in t or t in name):
            score = 1.0
        else:
            p_tokens = _tokens(name)
            token_score = 0.0
            if p_tokens and t_tokens:
                overlap = len(t_tokens & p_tokens)
                token_score = overlap / len(p_tokens)
                if overlap == len(p_tokens) and len(p_tokens) >= 2:
                    token_score = max(token_score, 0.85)
                elif overlap >= 1 and len(p_tokens) == 1:
                    token_score = max(token_score, 0.70)

            seq_score = SequenceMatcher(None, t, name).ratio()
            score = max(token_score * 0.9, seq_score)
        if score > best_score:
            best, best_score = place, score
    return best if best_score >= MATCH_THRESHOLD else None


def travel_minutes(km_straight: float) -> int:
    km_road = km_straight * ROAD_FACTOR
    return max(BUFFER_MINUTES, round(km_road / CITY_SPEED_KMH * 60 + BUFFER_MINUTES))


def _has_coords(a: Activity) -> bool:
    return a.latitude is not None and a.longitude is not None


def _day_km(activities: list[Activity]) -> float:
    total = 0.0
    for a, b in zip(activities, activities[1:]):
        if _has_coords(a) and _has_coords(b):
            total += haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)
    return total


def _optimise_order(day: ItineraryDay) -> float:
    """Reorders activities inside each time slot (never across slots) to minimise travel. Returns km saved."""
    day.activities.sort(key=_slot)  # stable: keeps the AI's order inside a slot
    acts = list(day.activities)

    positions: dict[int, list[int]] = {}
    for i, a in enumerate(acts):
        if _has_coords(a):
            positions.setdefault(_slot(a), []).append(i)
    movable = {slot: idx for slot, idx in positions.items() if len(idx) >= 2}
    if not movable:
        return 0.0

    slots = list(movable)
    options = [list(permutations(movable[s])) for s in slots]
    combinations = 1
    for o in options:
        combinations *= len(o)
    if combinations > MAX_COMBINATIONS:
        return 0.0

    base = _day_km(acts)
    best_cost, best_order = base, acts
    for combo in product(*options):
        candidate = list(acts)
        for slot, perm in zip(slots, combo):
            for position, source in zip(movable[slot], perm):
                candidate[position] = acts[source]
        cost = _day_km(candidate)
        if cost < best_cost - 1e-9:
            best_cost, best_order = cost, candidate

    day.activities[:] = best_order
    return base - best_cost


def _recompute_travel(day: ItineraryDay) -> None:
    """Use an OSRM driving route for each mapped consecutive pair; retain estimates as fallback."""
    for prev, current in zip(day.activities, day.activities[1:]):
        if _has_coords(prev) and _has_coords(current):
            route = get_route(prev.latitude, prev.longitude, current.latitude, current.longitude)
            current.travel_minutes_from_previous = max(0, round(route.duration_hours * 60))
            current.travel_source = route.source


def enrich_itinerary(days: list[ItineraryDay], places: list[Place]) -> dict:
    stats = {"activities": 0, "matched": 0, "days_reordered": 0, "km_saved": 0.0}
    for day in days:
        for activity in day.activities:
            stats["activities"] += 1
            place = match_place(activity.title, places)
            if place:
                activity.latitude, activity.longitude, activity.place_name = place.latitude, place.longitude, place.name
                stats["matched"] += 1
        saved = _optimise_order(day)
        if saved > 0.05:
            stats["days_reordered"] += 1
            stats["km_saved"] += saved
        _recompute_travel(day)
    stats["km_saved"] = round(stats["km_saved"], 1)
    return stats