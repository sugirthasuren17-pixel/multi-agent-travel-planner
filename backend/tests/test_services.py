
"""Tests retries, caching, fallbacks and parsing for every external service, using a fake network."""
import json
from datetime import date, timedelta

import httpx
import pytest
from pydantic import BaseModel

from app.config import settings
from app.services import cache, geocoding, gemini, http, places, routing
from app.services.http import ServiceError
from app.services.weather import fetch_weather


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Fresh cache file, no real sleeping, no real network."""
    monkeypatch.setattr(settings, "cache_path", str(tmp_path / "test-cache.db"))
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_min_interval_seconds", 0.0)
    monkeypatch.setattr(settings, "gemini_fallback_model", "")
    monkeypatch.setattr(settings, "gemini_cache_enabled", False)

    sleeps: list[float] = []
    monkeypatch.setattr(http, "_sleep", sleeps.append)
    monkeypatch.setattr(geocoding, "_sleep", sleeps.append)
    monkeypatch.setattr(gemini, "_sleep", sleeps.append)
    monkeypatch.setattr(routing, "_sleep", lambda s: None)
    monkeypatch.setattr(geocoding, "_last_call", 0.0)

    cache._counters.clear()
    yield sleeps
    monkeypatch.setattr(http, "_transport", None)


def fake_network(monkeypatch, handler):
    calls = []

    def wrapped(request):
        calls.append(request)
        return handler(request)

    monkeypatch.setattr(http, "_transport", httpx.MockTransport(wrapped))
    return calls


# ---------- http ----------
def test_retries_on_503_then_succeeds(monkeypatch, isolated):
    answers = iter([
        httpx.Response(503),
        httpx.Response(503),
        httpx.Response(200, json={"ok": True}),
    ])
    calls = fake_network(monkeypatch, lambda r: next(answers))
    assert http.request_json("GET", "https://example.test", service="t") == {"ok": True}
    assert len(calls) == 3
    assert len(isolated) == 2


def test_respects_retry_after_header(monkeypatch, isolated):
    answers = iter([
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(200, json={}),
    ])
    fake_network(monkeypatch, lambda r: next(answers))
    http.request_json("GET", "https://example.test", service="t")
    assert isolated == [7.0]


def test_gives_up_with_clear_error(monkeypatch):
    fake_network(monkeypatch, lambda r: httpx.Response(500))
    with pytest.raises(ServiceError, match="failed after 3 attempts"):
        http.request_json("GET", "https://example.test", service="t")


def test_client_errors_are_not_retried(monkeypatch):
    calls = fake_network(monkeypatch, lambda r: httpx.Response(404))
    with pytest.raises(ServiceError, match="HTTP 404"):
        http.request_json("GET", "https://example.test", service="t")
    assert len(calls) == 1


def test_network_errors_are_retried(monkeypatch):
    state = {"n": 0}

    def handler(request):
        state["n"] += 1
        if state["n"] < 3:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, json={"ok": 1})

    fake_network(monkeypatch, handler)
    assert http.request_json("GET", "https://example.test", service="t") == {"ok": 1}


# ---------- cache ----------
def test_cache_stores_and_expires(monkeypatch):
    cache.put("ns", "k", {"a": 1}, ttl_seconds=60)
    assert cache.get("ns", "k") == {"a": 1}
    assert cache.get("ns", "other") is cache.MISS
    monkeypatch.setattr(cache.time, "time", lambda: 10**12)
    assert cache.get("ns", "k") is cache.MISS


def test_cache_can_store_none():
    cache.put("ns", "k", None, 60)
    assert cache.get("ns", "k") is None


# ---------- geocoding ----------
def test_geocode_parses_and_caches(monkeypatch):
    calls = fake_network(
        monkeypatch,
        lambda r: httpx.Response(
            200,
            json=[{
                "lat": "13.08",
                "lon": "80.27",
                "display_name": "Chennai, India",
            }],
        ),
    )
    first = geocoding.geocode("Chennai, India")
    second = geocoding.geocode("  chennai, india ")
    assert first == {
        "latitude": 13.08,
        "longitude": 80.27,
        "display_name": "Chennai, India",
    }
    assert second == first
    assert len(calls) == 1
    assert "TravelPlannerStudentProject" in calls[0].headers["user-agent"]


def test_geocode_caches_not_found_but_not_failures(monkeypatch):
    calls = fake_network(monkeypatch, lambda r: httpx.Response(200, json=[]))
    assert geocoding.geocode("Nowhereville") is None
    assert geocoding.geocode("Nowhereville") is None
    assert len(calls) == 1

    calls2 = fake_network(monkeypatch, lambda r: httpx.Response(500))
    assert geocoding.geocode("Failing place") is None
    assert geocoding.geocode("Failing place") is None
    # One bounded network attempt per call; failures are not cached.
    assert len(calls2) == 2


# ---------- weather ----------
def _weather_payload(days=3, rain=0.0):
    start = date.today() + timedelta(days=1)
    return {
        "daily": {
            "time": [(start + timedelta(days=i)).isoformat() for i in range(days)],
            "weather_code": [0] * days,
            "temperature_2m_max": [30.0] * days,
            "temperature_2m_min": [20.0] * days,
            "precipitation_sum": [rain] * days,
            "precipitation_probability_max": [10] * days,
        }
    }


def test_weather_forecast_parsed_and_cached(monkeypatch):
    calls = fake_network(
        monkeypatch,
        lambda r: httpx.Response(200, json=_weather_payload(3)),
    )
    start = date.today() + timedelta(days=1)
    report = fetch_weather(
        "Munnar", 10.0, 77.0, start, start + timedelta(days=2)
    )
    assert report.data_quality == "forecast"
    assert len(report.daily) == 3 and report.avg_max_c == 30.0

    again = fetch_weather(
        "Munnar", 10.0, 77.0, start, start + timedelta(days=2)
    )
    assert again.avg_max_c == 30.0
    assert len(calls) == 1


def test_weather_far_dates_use_historical_archive(monkeypatch):
    calls = fake_network(
        monkeypatch,
        lambda r: httpx.Response(200, json=_weather_payload(2, rain=25.0)),
    )
    start = date.today() + timedelta(days=90)
    report = fetch_weather(
        "Munnar", 10.0, 77.0, start, start + timedelta(days=1)
    )
    assert report.data_quality == "historical_estimate"
    assert "archive-api" in str(calls[0].url)
    assert any("Heavy rain" in r for r in report.risks)
    assert report.daily[0].day == start


def test_weather_failure_raises_service_error(monkeypatch):
    fake_network(monkeypatch, lambda r: httpx.Response(503))
    start = date.today() + timedelta(days=1)
    with pytest.raises(ServiceError):
        fetch_weather("Munnar", 10.0, 77.0, start, start + timedelta(days=1))


# ---------- routing ----------
def test_osrm_route_parsed(monkeypatch):
    calls = fake_network(
        monkeypatch,
        lambda r: httpx.Response(
            200,
            json={
                "code": "Ok",
                "routes": [{"distance": 345600.0, "duration": 21600.0}],
            },
        ),
    )
    route = routing.get_route(13.08, 80.27, 12.97, 77.59)
    assert (
        route.distance_km,
        route.duration_hours,
        route.source,
        route.data_quality,
    ) == (345.6, 6.0, "osrm", "routed")
    assert "80.27,13.08;77.59,12.97" in str(calls[0].url)

    routing.get_route(13.08, 80.27, 12.97, 77.59)
    assert len(calls) == 1


def test_osrm_no_route_falls_back_to_labelled_estimate(monkeypatch):
    fake_network(
        monkeypatch,
        lambda r: httpx.Response(200, json={"code": "NoRoute"}),
    )
    route = routing.get_route(13.08, 80.27, 51.5, -0.12)
    assert route.source == "straight-line-estimate"
    assert route.data_quality == "estimate"
    assert route.distance_km > 1000


def test_osrm_outage_falls_back(monkeypatch):
    fake_network(monkeypatch, lambda r: httpx.Response(502))
    route = routing.get_route(13.08, 80.27, 12.97, 77.59)
    assert route.data_quality == "estimate"


# ---------- places ----------
def test_overpass_parses_nodes_and_ways_and_dedupes(monkeypatch):
    payload = {
        "elements": [
            {
                "type": "node",
                "lat": 10.1,
                "lon": 77.0,
                "tags": {"name": "Tea Museum", "tourism": "museum"},
            },
            {
                "type": "way",
                "center": {"lat": 10.2, "lon": 77.1},
                "tags": {"name": "Echo Point", "tourism": "viewpoint"},
            },
            {
                "type": "node",
                "lat": 10.3,
                "lon": 77.2,
                "tags": {"name": "tea museum", "tourism": "museum"},
            },
            {
                "type": "node",
                "lat": 10.4,
                "lon": 77.3,
                "tags": {"tourism": "attraction"},
            },
        ]
    }

    calls = fake_network(
        monkeypatch,
        lambda r: httpx.Response(200, json=payload),
    )
    found = places.find_places(10.0, 77.0, "attractions")
    assert [p.name for p in found] == ["Tea Museum", "Echo Point"]
    assert found[1].latitude == 10.2
    assert found[0].data_quality == "osm_community_data"
    assert calls[0].method == "POST"

    places.find_places(10.0, 77.0, "attractions")
    assert len(calls) == 1


def test_overpass_rejects_road_names_but_keeps_real_attractions():
    payload = {
        "elements": [
            {
                "type": "node",
                "lat": 10.1,
                "lon": 77.0,
                "tags": {
                    "name": "Kochi - Dhanushkodi Road",
                    "tourism": "attraction",
                },
            },
            {
                "type": "node",
                "lat": 10.2,
                "lon": 77.1,
                "tags": {
                    "name": "Echo Point",
                    "tourism": "viewpoint",
                },
            },
        ]
    }

    parsed = places._parse(payload, limit=25)

    assert [place.name for place in parsed["attractions"]] == ["Echo Point"]


def test_overpass_keeps_named_attraction_with_valid_coordinates():
    payload = {
        "elements": [
            {
                "type": "node",
                "lat": 10.2,
                "lon": 77.1,
                "tags": {
                    "name": "Attukad Waterfalls",
                    "tourism": "attraction",
                },
            }
        ]
    }

    parsed = places._parse(payload, limit=25)

    assert len(parsed["attractions"]) == 1
    assert parsed["attractions"][0].name == "Attukad Waterfalls"
    assert parsed["attractions"][0].latitude == 10.2
    assert parsed["attractions"][0].longitude == 77.1


def test_overpass_rejects_unknown_kind():
    with pytest.raises(ValueError):
        places.find_places(10.0, 77.0, "restaurants")


# ---------- gemini ----------
class Reply(BaseModel):
    text: str


def test_gemini_retries_with_the_delay_gemini_suggests(monkeypatch, isolated):
    attempts = iter([
        Exception("429 RESOURCE_EXHAUSTED retryDelay: '12s'"),
        Reply(text="hi"),
    ])

    def fake_call(model, prompt, schema, system):
        item = next(attempts)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(gemini, "_call", fake_call)
    assert gemini.generate_structured("p", Reply).text == "hi"
    assert 13.0 in isolated


def test_gemini_falls_back_to_second_model_when_daily_quota_is_gone(monkeypatch):
    monkeypatch.setattr(settings, "gemini_fallback_model", "backup-model")
    used = []

    def fake_call(model, prompt, schema, system):
        used.append(model)
        if model == settings.gemini_model:
            raise Exception("429 quota exceeded GenerateRequestsPerDay")
        return Reply(text="from backup")

    monkeypatch.setattr(gemini, "_call", fake_call)
    assert gemini.generate_structured("p", Reply).text == "from backup"
    assert used == [settings.gemini_model, "backup-model"]


def test_gemini_gives_clear_error_when_everything_fails(monkeypatch):
    monkeypatch.setattr(
        gemini,
        "_call",
        lambda *a: (_ for _ in ()).throw(Exception("boom")),
    )
    with pytest.raises(gemini.GeminiError, match="boom"):
        gemini.generate_structured("p", Reply)


def test_gemini_cache_reuses_identical_prompts(monkeypatch):
    monkeypatch.setattr(settings, "gemini_cache_enabled", True)
    count = {"n": 0}

    def fake_call(model, prompt, schema, system):
        count["n"] += 1
        return Reply(text="cached me")

    monkeypatch.setattr(gemini, "_call", fake_call)
    assert gemini.generate_structured("same", Reply).text == "cached me"
    assert gemini.generate_structured("same", Reply).text == "cached me"
    assert count["n"] == 1


def test_auto_provider_falls_back_to_freellmapi_after_gemini_quota_error(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "auto")
    monkeypatch.setattr(settings, "freellmapi_key", "test-free-key")
    calls = {"gemini": 0, "freellmapi": 0}

    def fail_gemini(*args):
        calls["gemini"] += 1
        raise RuntimeError("429 RESOURCE_EXHAUSTED per day quota")

    def succeed_free(*args):
        calls["freellmapi"] += 1
        return Reply(text="FreeLLMAPI fallback worked")

    monkeypatch.setattr(gemini, "_call", fail_gemini)
    monkeypatch.setattr(gemini, "_call_freellmapi", succeed_free)

    result = gemini.generate_structured("p", Reply)

    assert result.text == "FreeLLMAPI fallback worked"
    assert calls == {"gemini": 1, "freellmapi": 1}


def test_auto_provider_falls_back_to_freellmapi_after_gemini_timeout(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "auto")
    monkeypatch.setattr(settings, "freellmapi_key", "test-free-key")
    monkeypatch.setattr(
        gemini, "_call",
        lambda *args: (_ for _ in ()).throw(RuntimeError("504 DEADLINE_EXCEEDED")),
    )
    monkeypatch.setattr(
        gemini, "_call_freellmapi",
        lambda *args: Reply(text="recovered"),
    )

    assert gemini.generate_structured("p", Reply).text == "recovered"


def test_auto_provider_reports_both_provider_errors(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "auto")
    monkeypatch.setattr(settings, "freellmapi_key", "test-free-key")
    monkeypatch.setattr(
        gemini, "_call",
        lambda *args: (_ for _ in ()).throw(RuntimeError("Gemini quota exhausted")),
    )
    monkeypatch.setattr(
        gemini, "_call_freellmapi",
        lambda *args: (_ for _ in ()).throw(RuntimeError("FreeLLMAPI unavailable")),
    )

    with pytest.raises(gemini.GeminiError) as exc:
        gemini.generate_structured("p", Reply)
    assert "Gemini" in str(exc.value)
    assert "Gemini quota exhausted" in str(exc.value)
    assert "FreeLLMAPI: FreeLLMAPI unavailable" in str(exc.value)


def test_explicit_gemini_provider_does_not_switch_to_freellmapi(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "freellmapi_key", "test-free-key")
    free_calls = []
    monkeypatch.setattr(
        gemini, "_call",
        lambda *args: (_ for _ in ()).throw(RuntimeError("Gemini unavailable")),
    )
    monkeypatch.setattr(
        gemini, "_call_freellmapi",
        lambda *args: free_calls.append(True) or Reply(text="unexpected"),
    )

    with pytest.raises(gemini.GeminiError):
        gemini.generate_structured("p", Reply)
    assert free_calls == []


def test_gemini_requires_api_key(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "freellmapi_key", "")
    with pytest.raises(gemini.GeminiError, match="not set"):
        gemini.generate_structured("p", Reply)

# ---------- places: several servers, one combined request ----------
def _overpass_payload():
    return {
        "elements": [
            {
                "type": "node",
                "lat": 10.1,
                "lon": 77.0,
                "tags": {"name": "Tea Museum", "tourism": "museum"},
            },
            {
                "type": "node",
                "lat": 10.2,
                "lon": 77.1,
                "tags": {"name": "Tea Valley Inn", "tourism": "hotel"},
            },
            {
                "type": "way",
                "center": {"lat": 10.3, "lon": 77.2},
                "tags": {"name": "Hill Hostel", "tourism": "hostel"},
            },
        ]
    }


def test_places_tries_the_next_server_when_one_is_down(monkeypatch):
    monkeypatch.setattr(
        settings,
        "overpass_urls",
        "https://one.test/api,https://two.test/api",
    )

    def handler(request):
        if request.url.host == "one.test":
            return httpx.Response(502)
        return httpx.Response(200, json=_overpass_payload())

    calls = fake_network(monkeypatch, handler)
    result = places.find_all_places(10.0, 77.0)
    assert [p.name for p in result["attractions"]] == ["Tea Museum"]
    assert [p.name for p in result["lodging"]] == [
        "Tea Valley Inn",
        "Hill Hostel",
    ]
    assert {c.url.host for c in calls} == {"one.test", "two.test"}
    assert sum(c.url.host == "two.test" for c in calls) == 1


def test_places_query_asks_for_both_kinds_and_avoids_slow_relations():
    query = places._build_query(10.0, 77.0, 8000, 25)
    assert "tourism" in query and "museum" in query and "hotel" in query
    assert "relation" not in query and "nwr" not in query


def test_places_remembers_that_every_server_failed(monkeypatch):
    monkeypatch.setattr(
        settings,
        "overpass_urls",
        "https://one.test/api,https://two.test/api",
    )
    calls = fake_network(monkeypatch, lambda r: httpx.Response(504))

    with pytest.raises(ServiceError, match="all 2 server"):
        places.find_all_places(10.0, 77.0)

    attempts = len(calls)

    with pytest.raises(ServiceError, match="skipping"):
        places.find_all_places(10.0, 77.0)

    assert len(calls) == attempts


# ---------- gemini: backoff and thinking ----------
def test_gemini_waits_longer_after_an_overload_error(monkeypatch, isolated):
    attempts = iter([
        Exception("503 UNAVAILABLE high demand"),
        Exception("503 UNAVAILABLE"),
        Reply(text="ok"),
    ])

    def fake_call(model, prompt, schema, system):
        item = next(attempts)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(gemini, "_call", fake_call)
    assert gemini.generate_structured("p", Reply).text == "ok"
    assert isolated == [3.0, 10.0]


def test_gemini_stops_sending_the_thinking_setting_if_the_model_rejects_it(
    monkeypatch, isolated
):
    monkeypatch.setattr(gemini, "_thinking_disabled", False)
    attempts = iter([
        Exception("400 INVALID_ARGUMENT: thinking_budget is not supported"),
        Reply(text="ok"),
    ])

    def fake_call(model, prompt, schema, system):
        item = next(attempts)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(gemini, "_call", fake_call)
    assert gemini.generate_structured("p", Reply).text == "ok"
    assert gemini._thinking_disabled is True
    assert isolated == []
    monkeypatch.setattr(gemini, "_thinking_disabled", False)


def test_blank_optional_settings_do_not_crash(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("GEMINI_THINKING_BUDGET", "")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "")
    assert Settings().gemini_thinking_budget is None

