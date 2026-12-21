import time

from app.agents.common import log_entry
from app.graph.state import TripState
from app.schemas.trip import BudgetBreakdown
from app.services.budget_math import MISC_RATE, nights, rooms, stay_cost, transport_cost
from app.services.scenarios import build_scenarios, daily_costs, top_costs, what_if_savings

NAME = "Budget Optimization"

SAVING_TIPS = {
    "transport": "Compare cheaper travel modes (train or bus instead of flights), travel on weekdays, or book early.",
    "accommodation": "Choose a hostel or homestay, stay slightly outside the centre, or shorten the stay by a night.",
    "food": "Eat at local restaurants and street stalls instead of tourist-area restaurants.",
    "activities": "Swap paid attractions for free ones such as parks, markets and viewpoints.",
    "local_transport": "Use public transport or walk between nearby attractions.",
    "miscellaneous": "Reduce the other categories first. This line is a 10% safety margin on the total.",
}


def budget_agent(state: TripState) -> dict:
    """Pure arithmetic. Picks the best transport + stay combination that fits the budget."""
    started = time.monotonic()
    req = state["request"]
    transports = state.get("transport_options", [])
    stays = state.get("stay_options", [])
    days = state.get("itinerary", [])
    logs = [log_entry(NAME, "started", "Calculating the trip budget")]

    incomplete = []
    if not transports:
        incomplete.append("transport")
    if not stays:
        incomplete.append("accommodation")
    if not days:
        incomplete.append("itinerary")

    food = sum(d.food_cost_per_person for d in days) * req.travellers
    activities = sum(a.cost_per_person for d in days for a in d.activities) * req.travellers
    local = sum(d.local_transport_cost_total for d in days)
    flexible = food + activities + local

    def total_for(i: int | None, j: int | None) -> float:
        t = transports[i] if i is not None else None
        s = stays[j] if j is not None else None
        return (transport_cost(req, t) + stay_cost(req, s) + flexible) * (1 + MISC_RATE)

    def choices(options: list, locked: int | None) -> list:
        """All options, or only the one the traveller picked in chat."""
        if not options:
            return [None]
        if locked is not None and 0 <= locked < len(options):
            return [locked]
        return list(range(len(options)))

    locked_t = state.get("locked_transport_index")
    locked_s = state.get("locked_stay_index")
    combos = [(i, j, total_for(i, j)) for i in choices(transports, locked_t) for j in choices(stays, locked_s)]
    fits = [c for c in combos if c[2] <= req.budget]
    if fits:
        # Stay as close as possible to the agents' preferred options (index 0 = best fit).
        ti, sj, _ = min(fits, key=lambda c: ((c[0] or 0) + (c[1] or 0), c[2]))
    else:
        ti, sj, _ = min(combos, key=lambda c: c[2])

    chosen_t = transports[ti] if ti is not None else None
    chosen_s = stays[sj] if sj is not None else None

    optimisations = []
    baseline = total_for(0 if transports else None, 0 if stays else None)
    if transports and ti != 0 and locked_t is None:
        optimisations.append(f"Switched transport from {transports[0].mode} to {chosen_t.mode} to cut cost")
    if stays and sj != 0 and locked_s is None:
        optimisations.append(f"Switched stay from {stays[0].stay_type} to {chosen_s.stay_type} to cut cost")
    chosen_total = total_for(ti, sj)
    if optimisations and baseline > chosen_total:
        optimisations.append(f"Total saving from these switches: about {baseline - chosen_total:,.0f} {req.currency}")

    transport_total = transport_cost(req, chosen_t)
    stay_total = stay_cost(req, chosen_s)
    misc = (transport_total + stay_total + flexible) * MISC_RATE
    total = transport_total + stay_total + flexible + misc
    over = total > req.budget

    parts = {
        "transport": transport_total,
        "accommodation": stay_total,
        "food": food,
        "activities": activities,
        "local_transport": local,
        "miscellaneous": misc,
    }
    suggestions = []
    if over:
        biggest = max(parts, key=parts.get)
        share = parts[biggest] / total * 100 if total else 0
        suggestions.append(f"Over budget by about {total - req.budget:,.0f} {req.currency}. The biggest cost is {biggest.replace('_', ' ')} ({share:.0f}% of the total).")
        suggestions.append(SAVING_TIPS[biggest])
        suggestions.append(f"Or raise the budget by about {total - req.budget:,.0f} {req.currency}, shorten the trip, or pick a closer destination.")

    budget = BudgetBreakdown(
        currency=req.currency,
        total_budget=req.budget,
        transport=round(transport_total),
        accommodation=round(stay_total),
        food=round(food),
        activities=round(activities),
        local_transport=round(local),
        miscellaneous=round(misc),
        total_estimated=round(total),
        remaining=round(req.budget - total),
        over_budget=over,
        nights=nights(req),
        rooms=rooms(req),
        selected_transport_index=ti or 0,
        selected_stay_index=sj or 0,
        optimisations=optimisations,
        suggestions=suggestions,
        incomplete=incomplete,
        daily_costs=daily_costs(req, days),
        top_costs=top_costs(req, chosen_t, chosen_s, days),
        alternatives=build_scenarios(req, transports, stays, flexible, ti or 0, sj or 0),
        what_if=what_if_savings(req, transports, stays, ti or 0, sj or 0, flexible),
    )

    note = f"Estimated {budget.total_estimated:,.0f} of {req.budget:,.0f} {req.currency}"
    if over:
        note += " (OVER BUDGET)"
    if incomplete:
        note += f", missing data: {', '.join(incomplete)}"
    logs.append(log_entry(NAME, "completed", note, "calculation", started))
    return {
        "budget": budget,
        "selected_transport_index": budget.selected_transport_index,
        "selected_stay_index": budget.selected_stay_index,
        "agent_log": logs,
    }
