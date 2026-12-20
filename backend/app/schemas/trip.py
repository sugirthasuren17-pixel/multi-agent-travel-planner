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


# ---------- Destination research (Phase 3) ----------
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


class Destination(DestinationSuggestion):
    latitude: float | None = None
    longitude: float | None = None
    display_name: str | None = None
    geocode_source: str = "none"
    data_quality: str = "ai_estimate"


# ---------- Weather (Phase 3) ----------
class WeatherAdvice(BaseModel):
    summary: str
    indoor_alternatives: list[str]
    packing_tips: list[str]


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


# ---------- Orchestrator (Phase 4) ----------
class PlanStep(BaseModel):
    agent: str
    task: str


# ---------- Transport (Phase 4) ----------
class TransportSuggestion(BaseModel):
    mode: str
    description: str
    duration_hours: float
    cost_per_person_round_trip: float
    pros: list[str]
    cons: list[str]


class TransportResearch(BaseModel):
    options: list[TransportSuggestion]
    local_transport_advice: str
    reasoning: str


class TransportOption(TransportSuggestion):
    data_quality: str = "ai_estimate"


# ---------- Accommodation (Phase 4) ----------
class StaySuggestion(BaseModel):
    stay_type: str
    area: str
    why: str
    price_per_room_per_night: float
    amenities: list[str]
    pros: list[str]
    cons: list[str]


class StayResearch(BaseModel):
    options: list[StaySuggestion]
    reasoning: str


class StayOption(StaySuggestion):
    data_quality: str = "ai_estimate"
    availability: str = "not_checked"


# ---------- Itinerary (Phase 4) ----------
class ActivitySuggestion(BaseModel):
    time_slot: str  # morning | afternoon | evening
    title: str
    description: str
    duration_hours: float
    cost_per_person: float
    travel_minutes_from_previous: int
    indoor: bool
    tags: list[str]


class DaySuggestion(BaseModel):
    day_number: int
    theme: str
    activities: list[ActivitySuggestion]
    food_cost_per_person: float
    local_transport_cost_total: float


class ItineraryPlan(BaseModel):
    days: list[DaySuggestion]
    notes: str


class Activity(ActivitySuggestion):
    """An activity in the final plan. Coordinates exist only when it matches a real OpenStreetMap place."""

    latitude: float | None = None
    longitude: float | None = None
    place_name: str | None = None  # the matched real place
    travel_source: str = "ai_estimate"  # or "computed-from-osm-coordinates"


class ItineraryDay(DaySuggestion):
    activities: list[Activity]
    day_date: date
    weather_note: str = ""


# ---------- Budget (Phase 4, extended in Phase 6) ----------
class DayCost(BaseModel):
    day_number: int
    activities: float
    food: float
    local_transport: float
    total: float


class CostItem(BaseModel):
    label: str
    category: str
    amount: float


class PlanScenario(BaseModel):
    label: str  # Budget, Balanced, Comfort (merged when options coincide)
    transport_mode: str
    stay_type: str
    total_estimated: float
    fits_budget: bool
    difference_vs_selected: float
    note: str


class BudgetBreakdown(BaseModel):
    currency: str
    total_budget: float
    transport: float
    accommodation: float
    food: float
    activities: float
    local_transport: float
    miscellaneous: float
    total_estimated: float
    remaining: float
    over_budget: bool
    nights: int
    rooms: int
    selected_transport_index: int
    selected_stay_index: int
    optimisations: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    incomplete: list[str] = Field(default_factory=list)
    daily_costs: list[DayCost] = Field(default_factory=list)
    top_costs: list[CostItem] = Field(default_factory=list)
    alternatives: list[PlanScenario] = Field(default_factory=list)
    what_if: list[str] = Field(default_factory=list)
    data_quality: str = "ai_estimate"


# ---------- Critic (Phase 4) ----------
class CriticIssue(BaseModel):
    severity: str  # error | warning
    category: str  # schedule | budget | weather | preferences | transport | data
    message: str
    target_agent: str  # transport | accommodation | itinerary | user
    fixable: bool = True


class CriticReport(BaseModel):
    approved: bool
    issues: list[CriticIssue]
    checks_run: int
    revision: int
    summary: str


# ---------- External data (Phase 5) ----------
class RouteResult(BaseModel):
    distance_km: float
    duration_hours: float
    source: str  # "osrm" or "straight-line-estimate"
    data_quality: str  # "routed" or "estimate"
    note: str


class Place(BaseModel):
    name: str
    category: str
    latitude: float
    longitude: float
    source: str = "openstreetmap-overpass"
    data_quality: str = "osm_community_data"  # exists in OpenStreetMap; no prices or availability


# ---------- Agent log ----------
class AgentLogEntry(BaseModel):
    agent: str
    status: str  # started | completed | fallback | failed
    message: str
    data_source: str = ""
    duration_ms: int = 0
    timestamp: str
