from pydantic import BaseModel, Field


class CompareRow(BaseModel):
    name: str
    country: str
    region: str
    is_selected: bool
    suitability_score: int
    why_it_fits: str
    daily_cost_per_person: float  # AI estimate: food, local transport and activities
    food_and_activities_estimate: float  # that daily cost x days x travellers
    distance_km: float | None = None  # by road (OSRM) or a labelled estimate
    drive_hours: float | None = None
    route_quality: str | None = None
    avg_high_c: float | None = None
    avg_low_c: float | None = None
    total_rain_mm: float | None = None
    rainy_days: int | None = None
    weather_risks: list[str] = Field(default_factory=list)
    weather_quality: str | None = None  # forecast or historical_estimate
    top_attractions: list[str] = Field(default_factory=list)
    hidden_gems: list[str] = Field(default_factory=list)
    best_for: list[str] = Field(default_factory=list)
    drawbacks: list[str] = Field(default_factory=list)
    data_quality: str = "ai_estimate"


class DestinationComparison(BaseModel):
    currency: str
    rows: list[CompareRow]
    highlights: list[str]
    notes: list[str]


class Explanation(BaseModel):
    topic: str  # destination | transport | stay | itinerary | budget | review
    title: str
    summary: str
    evidence: list[str]
