from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app.graph import chat, replan
from app.graph.workflow import run_trip
from app.schemas.trip import TripRequest
from app.services import chat_store, jobs, plan_store
from app.services.compare import compare_destinations
from app.services.explain import explain_plan
from app.services import pdf_export
from app.services.map_data import build_map_data
from app.services.gemini import GeminiError

router = APIRouter(prefix="/trips", tags=["trips"])


class RegenerateDayBody(BaseModel):
    day_number: int = Field(ge=1)
    instruction: str = Field(default="", max_length=500)


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=chat.MAX_MESSAGE)


class BudgetBody(BaseModel):
    budget: float = Field(gt=0)


def _load(plan_id: str) -> dict:
    state = plan_store.get(plan_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    return state


@router.post("/plan")
def plan_trip(request: TripRequest):
    """Runs the full multi-agent workflow. Takes 30 to 90 seconds."""
    state = run_trip(request)
    return {"plan_id": plan_store.save(state), **state}


@router.post("/jobs", status_code=202)
def start_job(request: TripRequest):
    """Starts a plan in the background. Poll GET /trips/jobs/{job_id} for live steps and the plan_id when done."""
    return {"job_id": jobs.start(request)}


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {"job_id": job_id, **job}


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


@router.post("/{plan_id}/chat")
def chat_with_plan(plan_id: str, body: ChatBody):
    """One chat message. Answers questions, explains decisions and changes the plan. Reload the plan if `changed` is true."""
    if not body.message.strip():
        raise HTTPException(status_code=422, detail="Message cannot be empty.")
    try:
        return chat.handle_message(plan_id, body.message)
    except KeyError:
        raise HTTPException(status_code=404, detail="Plan not found.")


@router.get("/{plan_id}/chat")
def chat_history(plan_id: str):
    _load(plan_id)
    return {"messages": chat_store.history(plan_id), "can_undo": plan_store.can_undo(plan_id)}


@router.get("/{plan_id}/compare")
def compare(plan_id: str):
    """Side-by-side comparison of every destination the research agent considered."""
    return compare_destinations(_load(plan_id))


@router.get("/{plan_id}/explain")
def explain(plan_id: str):
    """How the agents reached each decision, in plain language."""
    return explain_plan(_load(plan_id))


class TitleBody(BaseModel):
    title: str = Field(max_length=120)


@router.get("")
def list_trips():
    """Every saved trip, newest first."""
    return {"trips": plan_store.list_trips()}


@router.patch("/{plan_id}")
def rename_trip(plan_id: str, body: TitleBody):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="The title cannot be empty.")
    if not plan_store.rename(plan_id, title):
        raise HTTPException(status_code=404, detail="Trip not found.")
    return {"plan_id": plan_id, "title": title}


@router.post("/{plan_id}/duplicate", status_code=201)
def duplicate_trip(plan_id: str):
    """Copies a trip (plan only, not its chat) so you can try a different version."""
    new_id = plan_store.duplicate(plan_id)
    if new_id is None:
        raise HTTPException(status_code=404, detail="Trip not found.")
    return {"plan_id": new_id}


@router.delete("/{plan_id}", status_code=204)
def delete_trip(plan_id: str):
    if not plan_store.delete(plan_id):
        raise HTTPException(status_code=404, detail="Trip not found.")
    return Response(status_code=204)


@router.get("/{plan_id}/pdf")
def download_pdf(plan_id: str):
    """The itinerary as a PDF, with every figure labelled as an estimate."""
    state = _load(plan_id)
    return Response(
        content=pdf_export.trip_pdf(state),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="wayfinder-{plan_id}.pdf"'},
    )
