from pydantic import BaseModel, Field

from app.schemas.trip import Place


class MapPoint(BaseModel):
    name: str
    latitude: float
    longitude: float


class RouteLeg(BaseModel):
    distance_km: float
    duration_min: float


class RouteLine(BaseModel):
    """A drawable route. coordinates are [latitude, longitude] pairs, ready for Leaflet."""

    coordinates: list[list[float]]
    distance_km: float
    duration_min: float
    legs: list[RouteLeg]
    source: str  # "osrm" or "straight-line-estimate"
    data_quality: str  # "routed" or "estimate"
    note: str


class MapStop(BaseModel):
    order: int
    title: str
    time_slot: str
    latitude: float
    longitude: float
    place_name: str | None = None
    cost_per_person: float = 0
    indoor: bool = False
    duration_hours: float = 0


class DayMap(BaseModel):
    day_number: int
    date: str
    theme: str
    stops: list[MapStop]
    route: RouteLine | None = None
    unmapped: int = 0  # activities that could not be matched to a real place


class TripMapData(BaseModel):
    origin: MapPoint | None = None
    destination: MapPoint | None = None
    trip_route: RouteLine | None = None
    attractions: list[Place] = Field(default_factory=list)
    lodging: list[Place] = Field(default_factory=list)
    days: list[DayMap] = Field(default_factory=list)
    mapped_stops: int = 0
    total_activities: int = 0
    notes: list[str] = Field(default_factory=list)
