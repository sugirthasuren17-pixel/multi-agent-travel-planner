import time

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import CriticIssue, CriticReport
from app.services.budget_math import MISC_RATE

NAME = "Travel Critic"
MAX_REVISIONS = 2
PIPELINE_ORDER = ["transport", "accommodation", "itinerary"]


def _covered(interest: str, days) -> bool:
    word = interest.lower().strip()
    for day in days:
        for a in day.activities:
            labels = [t.lower() for t in a.tags] + [a.title.lower()]
            if any(word in label or (label and label in word) for label in labels):
                return True
    return False


def critic_agent(state: TripState) -> dict:
    """Checks the plan with explicit rules and sends problems back to the responsible agent."""
    started = time.monotonic()
    req = state["request"]
    dest = state["selected_destination"]
    days = state.get("itinerary", [])
    budget = state.get("budget")
    revision = state.get("revision_count", 0)
    issues: list[CriticIssue] = []
    checks = 0

    # 1. Itinerary length
    checks += 1
    if len(days) != req.duration_days:
        issues.append(CriticIssue(
            severity="error", category="schedule", target_agent="itinerary",
            message=f"The itinerary has {len(days)} day(s) but the trip is {req.duration_days} day(s). Produce exactly {req.duration_days} days.",
        ))

    # 2. Daily schedule realism
    checks += 1
    for day in days:
        count = len(day.activities)
        travel = sum(a.travel_minutes_from_previous for a in day.activities)
        hours = sum(a.duration_hours for a in day.activities) + travel / 60
        label = f"Day {day.day_number}"
        if count == 0:
            issues.append(CriticIssue(severity="error", category="schedule", target_agent="itinerary", message=f"{label} has no activities."))
        if count > 5:
            issues.append(CriticIssue(severity="warning", category="schedule", target_agent="itinerary", message=f"{label} has {count} activities, which is crowded."))
        if hours > 13:
            issues.append(CriticIssue(
                severity="error", category="schedule", target_agent="itinerary",
                message=f"{label} is unrealistic: about {hours:.0f} hours of activities and travel. Keep each day under 11 hours.",
            ))
        if travel > 240:
            issues.append(CriticIssue(
                severity="error", category="schedule", target_agent="itinerary",
                message=f"{label} has {travel / 60:.1f} hours of travel between places. Group nearby attractions on the same day.",
            ))

    # 3. Weather vs plan
    checks += 1
    report = next((w for w in state.get("weather", []) if w.destination == dest.name), None)
    if report:
        stormy = {d.day for d in report.daily if (d.rain_mm or 0) >= 20 or (d.weather_code or 0) >= 95}
        for day in days:
            if day.day_date in stormy and day.activities and sum(a.indoor for a in day.activities) * 2 < len(day.activities):
                issues.append(CriticIssue(
                    severity="error", category="weather", target_agent="itinerary",
                    message=f"Day {day.day_number} has heavy rain or storms forecast but mostly outdoor activities. Make most of that day indoor.",
                ))

    # 4. Interests covered
    checks += 1
    if req.interests and days:
        missing = [i for i in req.interests if not _covered(i, days)]
        if missing:
            severe = len(missing) > len(req.interests) / 2
            issues.append(CriticIssue(
                severity="error" if severe else "warning", category="preferences", target_agent="itinerary",
                message=f"No activity matches these interests: {', '.join(missing)}. Add activities tagged with them.",
            ))

    # 5. Budget
    checks += 1
    if budget is None:
        issues.append(CriticIssue(severity="warning", category="data", target_agent="user", fixable=False, message="The budget could not be calculated."))
    else:
        for missing in budget.incomplete:
            if missing in ("transport", "accommodation"):
                # Usually a temporary AI outage, so the agent is asked to try again.
                issues.append(CriticIssue(
                    severity="error", category="data", target_agent=missing,
                    message=f"{missing.title()} options are missing (the AI service probably failed). Research them again.",
                ))
        if budget.over_budget:
            fixed = budget.transport + budget.accommodation
            current_flex = budget.food + budget.activities + budget.local_transport
            allowed_flex = budget.total_budget / (1 + MISC_RATE) - fixed
            if allowed_flex <= 0:
                issues.append(CriticIssue(
                    severity="error", category="budget", target_agent="user", fixable=False,
                    message=(
                        f"Even the cheapest transport and stay options cost {fixed:,.0f} {budget.currency}, "
                        f"which leaves nothing for food and activities. {' '.join(budget.suggestions[1:])}"
                    ),
                ))
            else:
                issues.append(CriticIssue(
                    severity="error", category="budget", target_agent="itinerary",
                    message=(
                        f"OVER BUDGET by {budget.total_estimated - budget.total_budget:,.0f} {budget.currency}. "
                        f"Keep food + activities + local transport under {allowed_flex:,.0f} {budget.currency} in total "
                        f"(currently {current_flex:,.0f}). Prefer free or low-cost attractions and cheaper meals."
                    ),
                ))

    # 6. Travel time vs trip length
    checks += 1
    options = state.get("transport_options", [])
    if options and budget:
        chosen = options[min(budget.selected_transport_index, len(options) - 1)]
        if chosen.duration_hours * 2 > req.duration_days * 24 * 0.35:
            issues.append(CriticIssue(
                severity="warning", category="transport", target_agent="transport",
                message=f"Round-trip travel by {chosen.mode} takes about {chosen.duration_hours * 2:.0f} hours, a large share of a {req.duration_days}-day trip.",
            ))

    # 7. Transport preference
    checks += 1
    if options and budget and req.transport_pref.lower() != "any":
        chosen = options[min(budget.selected_transport_index, len(options) - 1)]
        wanted = [w for w in req.transport_pref.lower().replace(",", " ").split() if w not in {"or", "and"}]
        if not any(w in chosen.mode.lower() for w in wanted):
            issues.append(CriticIssue(
                severity="warning", category="preferences", target_agent="transport",
                message=f"Chosen transport ({chosen.mode}) does not match your preference ({req.transport_pref}). Cost or time probably decided it.",
            ))

    # 8. Map data
    checks += 1
    if dest.latitude is None:
        issues.append(CriticIssue(severity="warning", category="data", target_agent="user", fixable=False, message=f"No map coordinates were found for {dest.name}, so route maps will be limited."))

    # Decide what happens next
    errors = [i for i in issues if i.severity == "error"]
    fixable = [i for i in errors if i.fixable]
    approved = not errors
    revising = bool(fixable) and revision < MAX_REVISIONS

    feedback: dict[str, list[str]] = {}
    next_step = "finalize"
    if revising:
        targets = {i.target_agent for i in fixable}
        for target in targets:
            feedback[target] = [i.message for i in fixable if i.target_agent == target]
        next_step = next(t for t in PIPELINE_ORDER if t in targets) + "_agent"

    warnings = len(issues) - len(errors)
    if approved:
        summary = f"Approved: {checks} checks passed with {warnings} warning(s)."
    elif revising:
        summary = f"{len(errors)} problem(s) found. Sending back to {next_step.replace('_agent', '')} (revision {revision + 1} of {MAX_REVISIONS})."
    else:
        summary = f"{len(errors)} problem(s) remain and cannot be fixed automatically. Needs your attention."

    report = CriticReport(approved=approved, issues=issues, checks_run=checks, revision=revision, summary=summary)
    status = "completed" if approved else "fallback"
    return {
        "critic": report,
        "critic_history": [report],
        "feedback": feedback,
        "revision_count": revision + (1 if revising else 0),
        "next_step": next_step,
        "agent_log": [log_entry(NAME, status, summary, "rules", started)],
    }
