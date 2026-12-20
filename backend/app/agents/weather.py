import time
from concurrent.futures import ThreadPoolExecutor

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import TripRequest, WeatherAdvice, WeatherReport
from app.services.gemini import GeminiError, generate_structured
from app.services.http import ServiceError
from app.services.weather import fetch_weather

NAME = "Weather Intelligence"

SYSTEM = """You are the Weather Intelligence Agent in a travel planning system.
You receive real weather data and detected risks. Give practical advice only.
Rules:
- Base advice on the data provided. Do not invent weather numbers.
- If the data is a historical estimate, say plainly that it is not a forecast.
- Suggest indoor or alternative activities that match the traveller's interests."""


def _advice_prompt(report: WeatherReport, req: TripRequest) -> str:
    return f"""Destination: {report.destination}
Dates: {req.start_date} to {req.end_date}
Data type: {report.data_quality} ({report.note})
Average high: {report.avg_max_c}°C, average low: {report.avg_min_c}°C
Total rain: {report.total_rain_mm} mm over {report.rainy_days} rainy day(s)
Detected risks: {report.risks or "none"}
Traveller interests: {", ".join(req.interests) or "none specified"}

Give a 2-sentence summary, 3 indoor or alternative activities, and 3 packing tips."""


def _write_advice(report: WeatherReport, req: TripRequest):
    try:
        return generate_structured(_advice_prompt(report, req), WeatherAdvice, system=SYSTEM), None
    except GeminiError as exc:
        return None, exc


def weather_agent(state: TripState) -> dict:
    req = state["request"]
    reports: list[WeatherReport] = []
    fetch_times: list[float] = []
    logs = []

    # Step 1: real weather data for every destination (fast, cached)
    for dest in state.get("destinations", []):
        started = time.monotonic()

        if dest.latitude is None or dest.longitude is None:
            logs.append(log_entry(NAME, "fallback", f"No coordinates for {dest.name}, weather skipped"))
            continue

        logs.append(log_entry(NAME, "started", f"Fetching weather for {dest.name}"))
        try:
            reports.append(fetch_weather(dest.name, dest.latitude, dest.longitude, req.start_date, req.end_date))
            fetch_times.append(started)
        except (ServiceError, KeyError, ValueError, IndexError) as exc:
            logs.append(log_entry(NAME, "failed", f"Weather data unavailable for {dest.name}: {exc}", "open-meteo", started))

    # Step 2: AI advice for all destinations at the same time, so slow AI replies overlap
    if reports:
        with ThreadPoolExecutor(max_workers=min(3, len(reports))) as pool:
            results = list(pool.map(lambda r: _write_advice(r, req), reports))

        for report, started, (advice, error) in zip(reports, fetch_times, results):
            if advice is not None:
                report.advice = advice
                logs.append(log_entry(NAME, "completed", f"{report.destination}: {report.data_quality}, {len(report.risks)} risk(s) flagged", report.source, started))
            else:
                report.advice = WeatherAdvice(
                    summary="AI weather advice is unavailable. See the data and risk flags above.",
                    indoor_alternatives=[],
                    packing_tips=[],
                )
                logs.append(log_entry(NAME, "fallback", f"{report.destination}: weather data OK, AI advice unavailable", report.source, started))

    return {"weather": reports, "agent_log": logs}
