from fastapi import APIRouter

from app.graph.workflow import run_trip
from app.schemas.trip import TripRequest

router = APIRouter(prefix="/trips", tags=["trips"])


@router.post("/plan")
def plan_trip(request: TripRequest):
    """Runs the full multi-agent workflow. Takes 30 to 90 seconds."""
    return run_trip(request)
