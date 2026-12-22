"""Trip endpoints. Every route requires a signed-in user, and every trip lookup is limited to that user's own trips."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.api.auth import CurrentUser, get_current_user
from app.graph import chat, replan
from app.graph.workflow import run_trip
from app.schemas.trip import TripRequest
from app.services import chat_store, jobs, pdf_export, plan_store
from app.services.compare import compare_destinations
from app.services.explain import explain_plan
from app.services.gemini import GeminiError
from app.services.map_data import build_map_data

router = APIRouter(prefix="/trips", tags=["trips"])


class RegenerateDayBody(BaseModel):
    day_number: int = Field(ge=1)
    instruction: str = Field(default="", max_length=500)


class BudgetBody(BaseModel):
    budget: float = Field(gt=0)


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=chat.MAX_MESSAGE)


class TitleBody(BaseModel):
    title: str = Field(max_length=120)


def _load(plan_id: str, user: CurrentUser) -> dict:
    """The plan, if it exists and belongs to this user. Anything else is reported as not found."""
    state = plan_store.get(plan_id, owner_id=user.id)
    if state is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    return state


@router.post("/plan")
def plan_trip(request: TripRequest, user: CurrentUser = Depends(get_current_user)):
    """Runs the full multi-agent workflow and waits for it. Prefer POST /trips/jobs, which does not hold a connection open."""
    state = run_trip(request)
    return {"plan_id": plan_store.save(state, owner_id=user.id), **state}


@router.post("/jobs", status_code=202)
def start_job(request: TripRequest, user: CurrentUser = Depends(get_current_user)):
    """Starts a plan in the background. Poll GET /trips/jobs/{job_id} for live steps and the plan_id when done."""
    return {"job_id": jobs.start(request, owner_id=user.id)}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: CurrentUser = Depends(get_current_user)):
    job = jobs.get(job_id, owner_id=user.id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    job.pop("owner_id", None)
    return {"job_id": job_id, **job}


@router.get("")
def list_trips(user: CurrentUser = Depends(get_current_user)):
    """Your saved trips, newest first."""
    return {"trips": plan_store.list_trips(owner_id=user.id)}


@router.get("/{plan_id}")
def get_plan(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    return {"plan_id": plan_id, **_load(plan_id, user)}


@router.get("/{plan_id}/map")
def get_plan_map(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    return build_map_data(_load(plan_id, user))


@router.post("/{plan_id}/regenerate-day")
def regenerate_day(plan_id: str, body: RegenerateDayBody, user: CurrentUser = Depends(get_current_user)):
    state = _load(plan_id, user)
    try:
        new_state = replan.regenerate_day(state, body.day_number, body.instruction)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except GeminiError as exc:
        raise HTTPException(status_code=502, detail=f"The AI service is unavailable, your plan is unchanged: {exc}")
    plan_store.update(plan_id, new_state)
    return {"plan_id": plan_id, **new_state}


@router.post("/{plan_id}/budget")
def change_budget(plan_id: str, body: BudgetBody, user: CurrentUser = Depends(get_current_user)):
    state = _load(plan_id, user)
    new_state = replan.change_budget(state, body.budget)
    plan_store.update(plan_id, new_state)
    return {"plan_id": plan_id, **new_state}


@router.post("/{plan_id}/chat")
def chat_with_plan(plan_id: str, body: ChatBody, user: CurrentUser = Depends(get_current_user)):
    """One chat message. Answers questions, explains decisions and changes the plan. Reload the plan if `changed` is true."""
    _load(plan_id, user)
    if not body.message.strip():
        raise HTTPException(status_code=422, detail="Message cannot be empty.")
    return chat.handle_message(plan_id, body.message)


@router.get("/{plan_id}/chat")
def chat_history(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    _load(plan_id, user)
    return {"messages": chat_store.history(plan_id), "can_undo": plan_store.can_undo(plan_id)}


@router.get("/{plan_id}/compare")
def compare(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    """Side-by-side comparison of every destination the research agent considered."""
    return compare_destinations(_load(plan_id, user))


@router.get("/{plan_id}/explain")
def explain(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    """How the agents reached each decision, in plain language."""
    return explain_plan(_load(plan_id, user))


@router.get("/{plan_id}/pdf")
def download_pdf(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    """The itinerary as a PDF, with every figure labelled as an estimate."""
    state = _load(plan_id, user)
    return Response(
        content=pdf_export.trip_pdf(state),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="wayfinder-{plan_id}.pdf"'},
    )


@router.patch("/{plan_id}")
def rename_trip(plan_id: str, body: TitleBody, user: CurrentUser = Depends(get_current_user)):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="The title cannot be empty.")
    if not plan_store.rename(plan_id, title, owner_id=user.id):
        raise HTTPException(status_code=404, detail="Trip not found.")
    return {"plan_id": plan_id, "title": title}


@router.post("/{plan_id}/duplicate", status_code=201)
def duplicate_trip(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    """Copies a trip (plan only, not its chat) so you can try a different version."""
    new_id = plan_store.duplicate(plan_id, owner_id=user.id)
    if new_id is None:
        raise HTTPException(status_code=404, detail="Trip not found.")
    return {"plan_id": new_id}


@router.delete("/{plan_id}", status_code=204)
def delete_trip(plan_id: str, user: CurrentUser = Depends(get_current_user)):
    if not plan_store.delete(plan_id, owner_id=user.id):
        raise HTTPException(status_code=404, detail="Trip not found.")
    return Response(status_code=204)
