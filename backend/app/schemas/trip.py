from datetime import date

from pydantic import BaseModel, Field, model_validator


# ---------- User input ----------
class TripRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=100)
    destination: str | None = Field(default=None, max_length=100)
    start_date: date
    end_date: date
    budget: float = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    travellers: int = Field(default=1, ge=1, le=20)
    interests: list[str] = Field(default_factory=list)
    accommodation_pref: str = "any"
    transport_pref: str = "any"
    special_requirements: str = ""

    @model_validator(mode="after")
    def check_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days > 30:
            raise ValueError("Trips longer than 31 days are not supported yet")
        return self

    @property
    def duration_days(self) -> int:
        return (self.end_date - self.start_date).days + 1


# ---------- What Gemini returns (structured output) ----------
class DestinationSuggestion(BaseModel):
    name: str
    country: str
    region: str
    why_it_fits: str
    top_attractions: list[str]
    hidden_gems: list[str]
    best_for: list[str]
    typical_daily_cost_per_person: float
    suitability_score: int
    drawbacks: list[str]


class DestinationResearch(BaseModel):
    suggestions: list[DestinationSuggestion]
    reasoning: str


class WeatherAdvice(BaseModel):
    summary: str
    indoor_alternatives: list[str]
    packing_tips: list[str]


# ---------- What we keep in the shared state ----------
class Destination(DestinationSuggestion):
    latitude: float | None = None
    longitude: float | None = None
    display_name: str | None = None
    geocode_source: str = "none"
    data_quality: str = "ai_estimate"


class DailyWeather(BaseModel):
    day: date
    weather_code: int | None = None
    condition: str = "Unknown"
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    rain_mm: float | None = None
    rain_probability_pct: float | None = None


class WeatherReport(BaseModel):
    destination: str
    source: str
    data_quality: str  # "forecast" or "historical_estimate"
    note: str
    daily: list[DailyWeather]
    avg_max_c: float | None = None
    avg_min_c: float | None = None
    total_rain_mm: float | None = None
    rainy_days: int = 0
    risks: list[str] = Field(default_factory=list)
    advice: WeatherAdvice | None = None


class AgentLogEntry(BaseModel):
    agent: str
    status: str  # started | completed | fallback | failed
    message: str
    data_source: str = ""
    duration_ms: int = 0
    timestamp: str