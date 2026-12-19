import operator
from typing import Annotated, TypedDict

from app.schemas.trip import AgentLogEntry, Destination, TripRequest, WeatherReport


class TripState(TypedDict, total=False):
    """The shared memory every agent reads from and writes to."""

    request: TripRequest
    destinations: list[Destination]
    research_reasoning: str
    weather: list[WeatherReport]
    # The reducer makes LangGraph append new log entries instead of overwriting them.
    agent_log: Annotated[list[AgentLogEntry], operator.add]