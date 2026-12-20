"""Tests for the destination and weather agents with a fake Gemini and fake services."""
import threading
import time
from datetime import date, timedelta

from app.agents import destination, weather
from app.schemas.trip import (
    DailyWeather, Destination, DestinationResearch, DestinationSuggestion, TripRequest, WeatherAdvice, WeatherReport,
)
from app.services.gemini import GeminiError
from app.services.http import ServiceError

START = date.today() + timedelta(days=5)
REQUEST = TripRequest(origin="Chennai, India", start_date=START, end_date=START + timedelta(days=2), budget=30000)


# ---------- destination ----------
def suggestion(name, country="India"):
    return DestinationSuggestion(
        name=name, country=country, region="r", why_it_fits="x", top_attractions=[], hidden_gems=[],
        best_for=[], typical_daily_cost_per_person=1000, suitability_score=8, drawbacks=[],
    )


def test_geocode_candidates_handle_combined_and_bracketed_names():
    assert destination.geocode_candidates("Kumbakonam and Thanjavur", "India") == [
        "Kumbakonam and Thanjavur, India", "Kumbakonam, India", "Thanjavur, India",
    ]
    assert destination.geocode_candidates("Mysuru (Mysore)", "India") == [
        "Mysuru (Mysore), India", "Mysuru, India", "Mysore, India",
    ]
    assert destination.geocode_candidates("Goa", "Unknown") == ["Goa"]


def test_destination_agent_finds_coordinates_for_a_combined_name(monkeypatch):
    research = DestinationResearch(suggestions=[suggestion("Kumbakonam and Thanjavur"), suggestion("Munnar")], reasoning="r")
    monkeypatch.setattr(destination, "generate_structured", lambda *a, **k: research)
    asked = []

    def fake_geocode(query):
        asked.append(query)
        known = {"Kumbakonam, India": (10.96, 79.37), "Munnar, India": (10.09, 77.06)}
        return {"latitude": known[query][0], "longitude": known[query][1], "display_name": query} if query in known else None

    monkeypatch.setattr(destination, "geocode", fake_geocode)
    result = destination.destination_agent({"request": REQUEST, "agent_log": []})
    first, second = result["destinations"]
    assert (first.latitude, first.longitude) == (10.96, 79.37)
    assert second.latitude == 10.09
    assert asked == ["Kumbakonam and Thanjavur, India", "Kumbakonam, India", "Munnar, India"]  # stops at the first hit
    assert not any("Could not find coordinates" in e.message for e in result["agent_log"])
    assert any("Used 'Kumbakonam, India'" in e.message for e in result["agent_log"])


def test_destination_agent_still_reports_places_it_cannot_find(monkeypatch):
    research = DestinationResearch(suggestions=[suggestion("Atlantis")], reasoning="r")
    monkeypatch.setattr(destination, "generate_structured", lambda *a, **k: research)
    monkeypatch.setattr(destination, "geocode", lambda q: None)
    result = destination.destination_agent({"request": REQUEST, "agent_log": []})
    assert result["destinations"][0].latitude is None
    assert any("Could not find coordinates for Atlantis" in e.message for e in result["agent_log"])


# ---------- weather ----------
def dest(name):
    return Destination(**suggestion(name).model_dump(), latitude=10.0, longitude=77.0)


def report_for(name, *a, **k):
    days = [DailyWeather(day=START + timedelta(days=i), condition="Clear", temp_max_c=30, temp_min_c=20, rain_mm=0) for i in range(3)]
    return WeatherReport(destination=name, source="open-meteo-forecast", data_quality="forecast", note="n", daily=days, avg_max_c=30, avg_min_c=20)


def test_weather_advice_is_written_for_all_destinations_at_the_same_time(monkeypatch):
    monkeypatch.setattr(weather, "fetch_weather", lambda name, *a: report_for(name))
    running, peak, lock = 0, 0, threading.Lock()

    def slow_gemini(prompt, schema, system=None, retries=3):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.15)
        with lock:
            running -= 1
        return WeatherAdvice(summary="s", indoor_alternatives=[], packing_tips=[])

    monkeypatch.setattr(weather, "generate_structured", slow_gemini)
    state = {"request": REQUEST, "destinations": [dest("A"), dest("B"), dest("C")], "agent_log": []}
    began = time.monotonic()
    result = weather.weather_agent(state)
    assert time.monotonic() - began < 0.4  # three calls overlapped instead of taking 3 x 0.15 s
    assert peak > 1
    assert [r.destination for r in result["weather"]] == ["A", "B", "C"]  # order preserved
    assert all(r.advice.summary == "s" for r in result["weather"])


def test_weather_survives_one_failed_lookup_and_one_failed_ai_call(monkeypatch):
    def fetch(name, *a):
        if name == "B":
            raise ServiceError("open-meteo failed after 3 attempts")
        return report_for(name)

    def gemini(prompt, schema, system=None, retries=3):
        if "Destination: C" in prompt:
            raise GeminiError("503")
        return WeatherAdvice(summary="ok", indoor_alternatives=[], packing_tips=[])

    monkeypatch.setattr(weather, "fetch_weather", fetch)
    monkeypatch.setattr(weather, "generate_structured", gemini)
    state = {"request": REQUEST, "destinations": [dest("A"), dest("B"), dest("C")], "agent_log": []}
    result = weather.weather_agent(state)
    by_name = {r.destination: r for r in result["weather"]}
    assert set(by_name) == {"A", "C"}  # B had no data at all
    assert by_name["A"].advice.summary == "ok"
    assert "unavailable" in by_name["C"].advice.summary  # data kept, advice replaced by a clear note
    statuses = {e.status for e in result["agent_log"]}
    assert {"failed", "fallback", "completed"} <= statuses
