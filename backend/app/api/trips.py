from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.graph import replan
from app.graph.workflow import run_trip
from app.schemas.trip import TripRequest
from app.services import plan_store
from app.services.map_data import build_map_data
from app.services.gemini import GeminiError

router = APIRouter(prefix="/trips", tags=["trips"])


class RegenerateDayBody(BaseModel):
    day_number: int = Field(ge=1)
    instruction: str = Field(default="", max_length=500)


class BudgetBody(BaseModel):
    budget: float = Field(gt=0)


def _load(plan_id: str) -> dict:
    state = plan_store.get(plan_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Plan not found. Plans are kept in memory until Phase 10.")
    return state


@router.post("/plan")
def plan_trip(request: TripRequest):
    """Runs the full multi-agent workflow. Takes 30 to 90 seconds."""
    state = run_trip(request)
    return {"plan_id": plan_store.save(state), **state}


@router.get("/{plan_id}")
def get_plan(plan_id: str):
    return {"plan_id": plan_id, **_load(plan_id)}


@router.get("/{plan_id}/map")
def get_plan_map(plan_id: str):
    """Everything the interactive map needs. Routes come from OSRM (cached), so the first call takes a few seconds."""
    return build_map_data(_load(plan_id))


@router.post("/{plan_id}/regenerate-day")
def regenerate_day(plan_id: str, body: RegenerateDayBody):
    state = _load(plan_id)
    try:
        new_state = replan.regenerate_day(state, body.day_number, body.instruction)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except GeminiError as exc:
        raise HTTPException(status_code=502, detail=f"The AI service is unavailable, your plan is unchanged: {exc}")
    plan_store.update(plan_id, new_state)
    return {"plan_id": plan_id, **new_state}


@router.post("/{plan_id}/budget")
def change_budget(plan_id: str, body: BudgetBody):
    state = _load(plan_id)
    new_state = replan.change_budget(state, body.budget)
    plan_store.update(plan_id, new_state)
    return {"plan_id": plan_id, **new_state}
