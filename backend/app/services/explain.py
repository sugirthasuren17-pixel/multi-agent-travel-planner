
"""Plain-language explanations of how the agents reached each decision, built from the recorded data."""
from app.schemas.insights import Explanation


def explain_plan(state: dict) -> list[Explanation]:
    req = state["request"]
    cur = req.currency
    out: list[Explanation] = []
    dest = state.get("selected_destination")
    budget = state.get("budget")

    if dest:
        options = state.get("destinations", [])

        if req.destination and options and options[0].name == dest.name:
            why = "you asked for it"
        elif dest.data_quality == "fallback":
            why = "AI research was unavailable, so it was used as a fallback"
        else:
            why = "it had the highest suitability score"

        evidence = [
            "Options considered: "
            + ", ".join(
                f"{d.name} ({'Not scored' if d.data_quality == 'fallback' else str(d.suitability_score) + '/10'})"
                for d in options
            )
            + "."
        ]

        evidence.append(f"Why it fits: {dest.why_it_fits}")

        if dest.drawbacks:
            evidence.append("Drawbacks to know about: " + "; ".join(dest.drawbacks))

        if state.get("research_reasoning"):
            evidence.append(f"Research agent's reasoning: {state['research_reasoning']}")

        evidence.append(
            "These scores and costs are AI estimates, not verified data."
            if dest.data_quality != "fallback"
            else "AI research was unavailable, so no suitability score or research-based recommendation was available."
        )

        out.append(
            Explanation(
                topic="destination",
                title="Why this destination",
                summary=f"{dest.name} was chosen because {why}.",
                evidence=evidence,
            )
        )

    transports = state.get("transport_options", [])
    if budget and transports:
        chosen = transports[budget.selected_transport_index]
        evidence = [
            f"{'-> ' if i == budget.selected_transport_index else ''}{o.mode}: about {o.duration_hours:g} h, ~{o.cost_per_person_round_trip:,.0f} {cur} per person round trip"
            for i, o in enumerate(transports)
        ]
        evidence += [o for o in budget.optimisations if "transport" in o.lower()]

        if state.get("locked_transport_index") is not None:
            evidence.append("You picked this option yourself, so the Budget agent kept it.")

        route = state.get("road_route")
        if route:
            evidence.append(
                f"Road distance: about {route.distance_km:,.0f} km, {route.duration_hours:.1f} h driving ({route.data_quality})."
            )

        if state.get("transport_notes"):
            evidence.append(state["transport_notes"])

        out.append(
            Explanation(
                topic="transport",
                title="Why this way of travelling",
                summary=f"{chosen.mode} is the plan's transport.",
                evidence=evidence,
            )
        )

    stays = state.get("stay_options", [])
    if budget and stays:
        chosen = stays[budget.selected_stay_index]
        evidence = [
            f"{'-> ' if i == budget.selected_stay_index else ''}{o.stay_type} in {o.area}: ~{o.price_per_room_per_night:,.0f} {cur} per room per night"
            for i, o in enumerate(stays)
        ]
        evidence += [o for o in budget.optimisations if "stay" in o.lower()]

        if state.get("locked_stay_index") is not None:
            evidence.append("You picked this option yourself, so the Budget agent kept it.")

        evidence.append(
            f"{budget.rooms} room(s) for {budget.nights} night(s). Availability and live prices were not checked."
        )

        out.append(
            Explanation(
                topic="stay",
                title="Why this kind of stay",
                summary=f"{chosen.stay_type} in {chosen.area}.",
                evidence=evidence,
            )
        )

    days = state.get("itinerary", [])
    if days:
        activities = [a for d in days for a in d.activities]
        located = [a for a in activities if a.place_name]

        evidence = [
            f"{len(located)} of {len(activities)} activities matched a real OpenStreetMap place, so they have map locations and computed travel times."
        ]

        for line in state.get("agent_log", []):
            if line.agent == "Itinerary Planning" and "reordered" in line.message:
                evidence.append(line.message.split(";")[-1].strip().capitalize() + ".")
                break

        report = next(
            (w for w in state.get("weather", []) if dest and w.destination == dest.name),
            None,
        )

        if report:
            wet = {d.day for d in report.daily if (d.rain_mm or 0) >= 10}
            for d in days:
                if d.day_date in wet and d.activities:
                    indoor = sum(a.indoor for a in d.activities)
                    evidence.append(
                        f"Day {d.day_number} has {d.weather_note or 'rain'}, so {indoor} of {len(d.activities)} activities are indoor."
                    )

        for interest in req.interests:
            hit = [
                str(d.day_number)
                for d in days
                if any(
                    interest.lower() in " ".join(a.tags + [a.title]).lower()
                    for a in d.activities
                )
            ]
            evidence.append(
                f"Interest '{interest}': "
                + (
                    f"covered on day(s) {', '.join(hit)}."
                    if hit
                    else "not clearly covered."
                )
            )

        if state.get("itinerary_notes"):
            evidence.append(f"Planner's notes: {state['itinerary_notes']}")

        out.append(
            Explanation(
                topic="itinerary",
                title="How the days were planned",
                summary=f"{len(days)} day(s), {len(activities)} activities, scheduled to limit travel and fit the weather.",
                evidence=evidence,
            )
        )

    if budget:
        evidence = [
            f"Transport {budget.transport:,.0f}, accommodation {budget.accommodation:,.0f}, food {budget.food:,.0f}, activities {budget.activities:,.0f}, local transport {budget.local_transport:,.0f}, 10% margin {budget.miscellaneous:,.0f} ({cur}).",
        ]
        evidence += [
            f"Biggest cost: {i.label}, {i.amount:,.0f}"
            for i in budget.top_costs[:3]
        ]
        evidence += budget.optimisations
        evidence += [
            f"{s.label}: {s.transport_mode} + {s.stay_type} = {s.total_estimated:,.0f} ({'fits' if s.fits_budget else 'over budget'})"
            for s in budget.alternatives
        ]
        evidence += budget.what_if
        evidence += budget.suggestions

        verdict = "over budget" if budget.over_budget else "within budget"

        out.append(
            Explanation(
                topic="budget",
                title="How the budget works",
                summary=f"Estimated {budget.total_estimated:,.0f} of {budget.total_budget:,.0f} {cur}, {verdict}.",
                evidence=evidence,
            )
        )

    history = state.get("critic_history", [])
    if history:
        evidence = []

        for n, report in enumerate(history, start=1):
            errors = [
                i.message for i in report.issues if i.severity == "error"
            ]
            evidence.append(
                f"Review {n}: {report.summary}"
                + (" Problems: " + " | ".join(errors) if errors else "")
            )

        out.append(
            Explanation(
                topic="review",
                title="How the plan was reviewed",
                summary=f"The Travel Critic reviewed the plan {len(history)} time(s).",
                evidence=evidence,
            )
        )

    return out
