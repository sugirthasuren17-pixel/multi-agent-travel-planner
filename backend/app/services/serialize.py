"""Converts the plan state to JSON and back, keeping every Pydantic type intact."""
import json

from pydantic import BaseModel

from app.schemas.trip import (
    AgentLogEntry, BudgetBreakdown, CriticReport, Destination, DailyWeather, ItineraryDay, Place, PlanStep,
    RouteResult, StayOption, TransportOption, TripRequest, WeatherReport, CriticIssue,
)

# Which Pydantic type each state key holds. Keys not listed are plain JSON values (numbers, text, lists of text).
SINGLE = {"request": TripRequest, "selected_destination": Destination, "budget": BudgetBreakdown,
          "critic": CriticReport, "road_route": RouteResult}
MANY = {"plan": PlanStep, "destinations": Destination, "weather": WeatherReport,
        "transport_options": TransportOption, "stay_options": StayOption, "itinerary": ItineraryDay,
        "critic_history": CriticReport, "agent_log": AgentLogEntry}


def encode(state: dict) -> str:
    out: dict = {}
    for key, value in state.items():
        if isinstance(value, BaseModel):
            out[key] = value.model_dump(mode="json")
        elif key == "places" and isinstance(value, dict):
            out[key] = {k: [p.model_dump(mode="json") for p in v] for k, v in value.items()}
        elif isinstance(value, list):
            out[key] = [v.model_dump(mode="json") if isinstance(v, BaseModel) else v for v in value]
        else:
            out[key] = value
    return json.dumps(out)


def decode(text: str) -> dict:
    raw = json.loads(text)
    state: dict = {}
    for key, value in raw.items():
        if key in SINGLE:
            state[key] = SINGLE[key].model_validate(value) if value is not None else None
        elif key in MANY:
            state[key] = [MANY[key].model_validate(v) for v in value]
        elif key == "places":
            state[key] = {k: [Place.model_validate(p) for p in v] for k, v in value.items()}
        else:
            state[key] = value
    return state
