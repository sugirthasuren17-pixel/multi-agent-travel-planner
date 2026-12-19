from datetime import date, timedelta

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import PlanStep
from app.services.weather import FORECAST_LIMIT_DAYS

NAME = "Orchestrator"

DISCLAIMERS = [
    "All prices, durations and costs are AI estimates, not verified live prices.",
    "Hotel availability and prices were not checked. Stay options describe a type of place and an area, not a specific booking.",
    "Nothing has been booked. Any booking or payment needs your explicit approval.",
]


def orchestrator_plan(state: TripState) -> dict:
    """Understands the request, breaks it into subtasks and records who does what."""
    req = state["request"]
    started_logs = []

    if req.destination:
        research_task = f"Evaluate {req.destination} honestly and propose 2 alternatives to compare"
    else:
        research_task = "Suggest the 3 destinations that best match interests, budget and dates"

    near_term = req.start_date >= date.today() and req.end_date <= date.today() + timedelta(days=FORECAST_LIMIT_DAYS)
    weather_task = "Fetch the live forecast" if near_term else "Fetch same-dates historical weather (labelled as an estimate)"

    steps = [
        PlanStep(agent="Destination Research", task=research_task),
        PlanStep(agent="Weather Intelligence", task=weather_task + " and flag risks"),
        PlanStep(agent="Transportation", task=f"Compare ways to travel from {req.origin} (preference: {req.transport_pref})"),
        PlanStep(agent="Accommodation", task=f"Recommend stay types for {req.travellers} traveller(s) (preference: {req.accommodation_pref})"),
        PlanStep(agent="Itinerary Planning", task=f"Build a realistic {req.duration_days}-day plan around: {', '.join(req.interests) or 'general sightseeing'}"),
        PlanStep(agent="Budget Optimization", task=f"Keep the total within {req.budget:,.0f} {req.currency}"),
        PlanStep(agent="Travel Critic", task="Validate budget, schedule, weather and preferences; request fixes if needed"),
    ]
    started_logs.append(
        log_entry(NAME, "completed", f"Split the request into {len(steps)} subtasks for {req.duration_days} day(s)", "rules")
    )
    return {"plan": steps, "revision_count": 0, "feedback": {}, "agent_log": started_logs}


def orchestrator_select(state: TripState) -> dict:
    """Chooses the destination the rest of the agents will plan for."""
    req = state["request"]
    destinations = state["destinations"]

    if req.destination:
        chosen = destinations[0]
        reason = f"Planning for {chosen.name}, the destination you chose"
    else:
        chosen = max(destinations, key=lambda d: d.suitability_score)
        reason = f"Selected {chosen.name} (suitability {chosen.suitability_score}/10, highest of {len(destinations)} option(s))"

    return {
        "selected_destination": chosen,
        "agent_log": [log_entry(NAME, "completed", reason, "rules")],
    }


def orchestrator_finalize(state: TripState) -> dict:
    """Assembles the final status and a short summary."""
    req = state["request"]
    critic = state.get("critic")
    budget = state.get("budget")
    dest = state.get("selected_destination")

    if not state.get("destinations") or dest is None:
        status = "failed"
    elif critic and critic.approved:
        status = "approved"
    else:
        status = "needs_attention"

    disclaimers = list(DISCLAIMERS)
    for report in state.get("weather", []):
        if dest and report.destination == dest.name and report.data_quality == "historical_estimate":
            disclaimers.append("Weather shows past conditions for the same dates. It is not a forecast.")

    summary = {
        "status": status,
        "destination": dest.name if dest else None,
        "days": req.duration_days,
        "currency": req.currency,
        "total_budget": budget.total_budget if budget else req.budget,
        "total_estimated": budget.total_estimated if budget else None,
        "remaining": budget.remaining if budget else None,
        "revisions_used": state.get("revision_count", 0),
        "open_issues": [i.message for i in critic.issues if i.severity == "error"] if critic else [],
        "disclaimers": disclaimers,
    }
    message = {
        "approved": "Plan approved by the Travel Critic",
        "needs_attention": "Plan finished but the Critic still has open problems",
        "failed": "No plan could be produced",
    }[status]
    return {"final_status": status, "summary": summary, "agent_log": [log_entry(NAME, "completed", message, "rules")]}
