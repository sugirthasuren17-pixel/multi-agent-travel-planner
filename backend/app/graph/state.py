import operator
from typing import Annotated, Any, TypedDict

from app.schemas.trip import (
    AgentLogEntry,
    BudgetBreakdown,
    CriticReport,
    Destination,
    ItineraryDay,
    PlanStep,
    Place,
    RouteResult,
    StayOption,
    TransportOption,
    TripRequest,
    WeatherReport,
)


class TripState(TypedDict, total=False):
    """The shared memory every agent reads from and writes to."""

    request: TripRequest
    plan: list[PlanStep]

    # Destination Research + Weather
    destinations: list[Destination]
    research_reasoning: str
    weather: list[WeatherReport]
    selected_destination: Destination
    places: dict[str, list[Place]]  # real OpenStreetMap places: attractions, lodging
    road_route: RouteResult | None

    # Transport + Accommodation
    transport_options: list[TransportOption]
    transport_notes: str
    selected_transport_index: int
    stay_options: list[StayOption]
    stay_notes: str
    selected_stay_index: int

    # Itinerary + Budget
    itinerary: list[ItineraryDay]
    itinerary_notes: str
    budget: BudgetBreakdown

    # Critic loop
    critic: CriticReport
    critic_history: Annotated[list[CriticReport], operator.add]  # one report per review pass
    feedback: dict[str, list[str]]  # target agent -> messages from the Critic
    revision_count: int
    next_step: str  # which node the Critic routes to

    # Choices the traveller made in chat, which the Budget agent must respect
    locked_transport_index: int | None
    locked_stay_index: int | None

    # Result
    final_status: str  # approved | needs_attention | failed
    summary: dict[str, Any]

    # The reducer makes LangGraph append new log entries instead of overwriting them.
    agent_log: Annotated[list[AgentLogEntry], operator.add]
