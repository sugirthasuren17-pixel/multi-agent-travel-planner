"""Tests for route lines and the map data endpoint, with a fake OSRM."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import trips
from app.config import settings
from app.main import app
from app.services import cache, http, map_data, plan_store, routing

from conftest import TEST_USER
from test_workflow import make_request, run  # noqa: F401  (run is a fixture)


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "cache_path", str(tmp_path / "map-cache.db"))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    pauses: list[float] = []
    monkeypatch.setattr(routing, "_sleep", pauses.append)
    monkeypatch.setattr(routing, "_last_call", 0.0)
    cache._counters.clear()
    yield pauses
    monkeypatch.setattr(http, "_transport", None)


def fake_osrm(monkeypatch, fail=False):
    """Answers like OSRM: one geometry point per waypoint, 10 km and 15 minutes per leg."""
    calls = []

    def handler(request):
        calls.append(request)
        if fail:
            return httpx.Response(502)
        waypoints = request.url.path.rsplit("/", 1)[1].split(";")
        coords = [[float(w.split(",")[0]), float(w.split(",")[1])] for w in waypoints]  # [lon, lat]
        legs = [{"distance": 10000, "duration": 900} for _ in waypoints[1:]]
        route = {"distance": 10000 * len(legs), "duration": 900 * len(legs), "geometry": {"type": "LineString", "coordinates": coords}, "legs": legs}
        return httpx.Response(200, json={"code": "Ok", "routes": [route]})

    monkeypatch.setattr(http, "_transport", httpx.MockTransport(handler))
    return calls


POINTS = [(11.93, 79.83), (11.95, 79.80), (12.00, 79.81)]


# ---------- route lines ----------
def test_route_line_swaps_to_lat_lon_and_reads_legs(monkeypatch):
    calls = fake_osrm(monkeypatch)
    line = routing.get_route_line(POINTS)
    assert line.coordinates[0] == [11.93, 79.83]  # OSRM sends [lon, lat]; Leaflet wants [lat, lon]
    assert (line.distance_km, line.duration_min, line.source, line.data_quality) == (20.0, 30, "osrm", "routed")
    assert [(l.distance_km, l.duration_min) for l in line.legs] == [(10.0, 15), (10.0, 15)]
    url = str(calls[0].url)
    assert "79.83,11.93;79.8,11.95;79.81,12.0" in url and "geometries=geojson" in url


def test_route_line_is_cached(monkeypatch):
    calls = fake_osrm(monkeypatch)
    routing.get_route_line(POINTS)
    routing.get_route_line(POINTS)
    assert len(calls) == 1


def test_route_line_falls_back_to_labelled_straight_lines(monkeypatch):
    fake_osrm(monkeypatch, fail=True)
    line = routing.get_route_line(POINTS)
    assert line.source == "straight-line-estimate" and line.data_quality == "estimate"
    assert line.coordinates == [[11.93, 79.83], [11.95, 79.8], [12.0, 79.81]]
    assert len(line.legs) == 2 and line.distance_km > 0


def test_osrm_requests_are_paced(monkeypatch, isolated):
    fake_osrm(monkeypatch)
    routing.get_route_line(POINTS)
    routing.get_route_line(POINTS[:2])  # different points, so a real second request
    assert isolated and 0 < isolated[0] <= routing.MIN_INTERVAL_SECONDS


# ---------- map data ----------
def with_coordinates(state):
    """Gives some activities real coordinates, as the itinerary geography step does."""
    spots = [(11.934, 79.835), (11.931, 79.838), (12.007, 79.810), (11.889, 79.812)]
    day1, day2, day3 = state["itinerary"][:3]
    for activity, (lat, lon) in zip(day1.activities, spots[:3]):
        activity.latitude, activity.longitude, activity.place_name = lat, lon, activity.title
    day2.activities[0].latitude, day2.activities[0].longitude = spots[3]
    return state  # day 3 has nothing mapped


def test_map_data_for_a_plan(run, monkeypatch):
    state, _ = run(make_request())
    state = with_coordinates(state)
    monkeypatch.setattr(map_data, "geocode", lambda q: {"latitude": 13.08, "longitude": 80.27, "display_name": q})
    fake_osrm(monkeypatch)

    data = map_data.build_map_data(state)
    assert data.destination.name == "Munnar" and data.origin.name == "Chennai, India"
    assert data.trip_route.source == "osrm"
    assert [p.name for p in data.attractions] == ["Eravikulam National Park"]  # from the fake places step
    assert [p.name for p in data.lodging] == ["Tea Valley Inn"]

    day1, day2, day3 = data.days[:3]
    assert [s.order for s in day1.stops] == [1, 2, 3] and day1.route and len(day1.route.legs) == 2
    assert len(day2.stops) == 1 and day2.route is None  # one stop cannot make a route
    assert day2.unmapped == 2
    assert day3.stops == [] and day3.unmapped == 3
    assert data.mapped_stops == 4 and data.total_activities == 12
    assert any("4 of 12 activities" in n for n in data.notes)


def test_map_data_without_destination_coordinates(run):
    state, _ = run(make_request())
    state["selected_destination"].latitude = None
    data = map_data.build_map_data(state)
    assert data.destination is None and data.days == []
    assert "nothing to show" in data.notes[0]


def test_map_data_survives_osrm_outage(run, monkeypatch):
    state, _ = run(make_request())
    state = with_coordinates(state)
    monkeypatch.setattr(map_data, "geocode", lambda q: None)  # origin not found
    fake_osrm(monkeypatch, fail=True)
    data = map_data.build_map_data(state)
    assert data.origin is None and data.trip_route is None
    assert data.days[0].route.data_quality == "estimate"  # still drawable, honestly labelled


def test_map_endpoint(run, monkeypatch):
    state, _ = run(make_request())
    state = with_coordinates(state)
    plan_id = plan_store.save(state, owner_id=TEST_USER.id)
    monkeypatch.setattr(map_data, "geocode", lambda q: {"latitude": 13.08, "longitude": 80.27, "display_name": q})
    fake_osrm(monkeypatch)
    client = TestClient(app)

    response = client.get(f"/trips/{plan_id}/map")
    assert response.status_code == 200
    body = response.json()
    assert body["destination"]["name"] == "Munnar"
    assert body["days"][0]["route"]["coordinates"][0] == [11.934, 79.835]
    assert client.get("/trips/unknown/map").status_code == 404
