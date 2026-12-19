from datetime import date, timedelta

from app.schemas.trip import DailyWeather, WeatherReport
from app.services import cache, http

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_LIMIT_DAYS = 15
FORECAST_TTL = 3600
HISTORICAL_TTL = 30 * 86400

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    56: "Freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Light showers", 81: "Showers", 82: "Violent showers",
    85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}


def _shift_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year - years)
    except ValueError:  # 29 February
        return d.replace(year=d.year - years, day=28)


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def detect_risks(days: list[DailyWeather]) -> list[str]:
    """Rule-based risk detection. Plain code, no AI, so it is predictable and testable."""
    risks = []

    hot = [d for d in days if d.temp_max_c is not None and d.temp_max_c >= 38]
    if hot:
        risks.append(f"Extreme heat (38°C or more) on {len(hot)} day(s). Do outdoor activities early morning or evening.")

    cold = [d for d in days if d.temp_min_c is not None and d.temp_min_c <= 5]
    if cold:
        risks.append(f"Very cold nights (5°C or below) on {len(cold)} day(s). Pack warm layers.")

    heavy = [d for d in days if d.rain_mm is not None and d.rain_mm >= 20]
    if heavy:
        first = heavy[0].day.strftime("%d %b")
        risks.append(f"Heavy rain (20 mm or more) on {len(heavy)} day(s), starting {first}. Keep indoor backups ready.")

    storms = [d for d in days if d.weather_code is not None and d.weather_code >= 95]
    if storms:
        risks.append(f"Thunderstorms possible on {len(storms)} day(s). Avoid exposed outdoor activities.")

    rainy = [d for d in days if d.rain_mm is not None and d.rain_mm >= 1]
    if days and len(rainy) / len(days) >= 0.5:
        risks.append("Rain on at least half of the days. Plan flexible, weather-proof activities.")

    return risks


def fetch_weather(destination: str, latitude: float, longitude: float, start: date, end: date) -> WeatherReport:
    today = date.today()
    is_forecast = start >= today and end <= today + timedelta(days=FORECAST_LIMIT_DAYS)

    if is_forecast:
        url = FORECAST_URL
        query_start, query_end = start, end
        variables = "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max"
        source = "open-meteo-forecast"
        quality = "forecast"
        note = "Live forecast from Open-Meteo."
        ttl = FORECAST_TTL
    else:
        years_back = 1
        while _shift_years(end, years_back) > today - timedelta(days=7):
            years_back += 1
        url = ARCHIVE_URL
        query_start, query_end = _shift_years(start, years_back), _shift_years(end, years_back)
        variables = "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum"
        source = "open-meteo-historical-archive"
        quality = "historical_estimate"
        note = (
            f"Your dates are beyond the {FORECAST_LIMIT_DAYS}-day forecast range. "
            f"Showing actual weather from {query_start} to {query_end} as a typical-conditions estimate, not a forecast."
        )
        ttl = HISTORICAL_TTL

    cache_key = f"{latitude:.2f},{longitude:.2f},{start},{end},{quality}"
    cached = cache.get("open-meteo", cache_key)
    if cached is not cache.MISS:
        report = WeatherReport.model_validate(cached)
        report.destination = destination
        return report

    payload = http.request_json(
        "GET", url, service="open-meteo",
        params={
            "latitude": latitude,
            "longitude": longitude,
            "daily": variables,
            "timezone": "auto",
            "start_date": query_start.isoformat(),
            "end_date": query_end.isoformat(),
        },
    )
    daily = payload["daily"]

    count = len(daily["time"])
    probabilities = daily.get("precipitation_probability_max", [None] * count)

    days = []
    for i in range(count):
        code = daily["weather_code"][i]
        days.append(
            DailyWeather(
                day=start + timedelta(days=i),  # always shown against the user's trip dates
                weather_code=code,
                condition=WMO_CODES.get(code, "Unknown") if code is not None else "Unknown",
                temp_max_c=daily["temperature_2m_max"][i],
                temp_min_c=daily["temperature_2m_min"][i],
                rain_mm=daily["precipitation_sum"][i],
                rain_probability_pct=probabilities[i],
            )
        )

    maxes = [d.temp_max_c for d in days if d.temp_max_c is not None]
    mins = [d.temp_min_c for d in days if d.temp_min_c is not None]
    rains = [d.rain_mm for d in days if d.rain_mm is not None]

    report = WeatherReport(
        destination=destination,
        source=source,
        data_quality=quality,
        note=note,
        daily=days,
        avg_max_c=_avg(maxes),
        avg_min_c=_avg(mins),
        total_rain_mm=round(sum(rains), 1) if rains else None,
        rainy_days=len([d for d in days if d.rain_mm is not None and d.rain_mm >= 1]),
        risks=detect_risks(days),
    )
    cache.put("open-meteo", cache_key, report.model_dump(mode="json"), ttl)
    return report
