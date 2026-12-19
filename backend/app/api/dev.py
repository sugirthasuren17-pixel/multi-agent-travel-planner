from fastapi import APIRouter

from app.agents.destination import destination_agent
from app.agents.weather import weather_agent
from app.schemas.trip import TripRequest
from app.services.diagnostics import run_checks

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/run-agents")
def run_agents(request: TripRequest):
    """Development helper: runs the two research agents in order and returns the shared state."""
    state: dict = {"request": request, "agent_log": []}
    for agent in (destination_agent, weather_agent):
        update = agent(state)
        logs = update.pop("agent_log", [])
        state.update(update)
        state["agent_log"] = state["agent_log"] + logs
    return {key: value for key, value in state.items() if key != "request"}


@router.get("/api-status")
def api_status():
    """Pings every external service once and reports success, speed and usage counters."""
    return run_checks()
