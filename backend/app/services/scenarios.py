"""Budget analysis: per-day costs, biggest costs, price scenarios and what-if savings. Plain arithmetic."""
from app.schemas.trip import CostItem, DayCost, ItineraryDay, PlanScenario, StayOption, TransportOption, TripRequest
from app.services.budget_math import MISC_RATE, nights, rooms, stay_cost, transport_cost


def daily_costs(req: TripRequest, days: list[ItineraryDay]) -> list[DayCost]:
    result = []
    for d in days:
        activities = sum(a.cost_per_person for a in d.activities) * req.travellers
        food = d.food_cost_per_person * req.travellers
        local = d.local_transport_cost_total
        result.append(DayCost(
            day_number=d.day_number, activities=round(activities), food=round(food),
            local_transport=round(local), total=round(activities + food + local),
        ))
    return result


def top_costs(req: TripRequest, transport: TransportOption | None, stay: StayOption | None,
              days: list[ItineraryDay], limit: int = 5) -> list[CostItem]:
    items: list[CostItem] = []
    if transport:
        items.append(CostItem(label=f"{transport.mode} (round trip)", category="transport", amount=round(transport_cost(req, transport))))
    if stay:
        items.append(CostItem(label=f"{stay.stay_type}, {nights(req)} night(s)", category="accommodation", amount=round(stay_cost(req, stay))))
    for d in days:
        for a in d.activities:
            if a.cost_per_person > 0:
                items.append(CostItem(label=f"Day {d.day_number}: {a.title}", category="activities", amount=round(a.cost_per_person * req.travellers)))
    return sorted(items, key=lambda i: i.amount, reverse=True)[:limit]


def _total(req: TripRequest, t: TransportOption, s: StayOption, flexible: float) -> float:
    return (transport_cost(req, t) + stay_cost(req, s) + flexible) * (1 + MISC_RATE)


def build_scenarios(req: TripRequest, transports: list[TransportOption], stays: list[StayOption],
                    flexible: float, selected_t: int, selected_s: int) -> list[PlanScenario]:
    """Budget / Balanced / Comfort versions of the same itinerary, using the researched options."""
    if not transports or not stays:
        return []

    combos = [(i, j, _total(req, t, s, flexible)) for i, t in enumerate(transports) for j, s in enumerate(stays)]
    selected_total = _total(req, transports[selected_t], stays[selected_s], flexible)
    cheapest = min(combos, key=lambda c: c[2])
    priciest = max(combos, key=lambda c: c[2])

    labelled: dict[tuple[int, int], list[str]] = {}
    for label, combo in (("Budget", cheapest), ("Balanced", (selected_t, selected_s, selected_total)), ("Comfort", priciest)):
        labelled.setdefault((combo[0], combo[1]), []).append(label)

    notes = {
        "Budget": "Cheapest combination of the researched options",
        "Balanced": "The plan shown, the best fit that stays within budget where possible",
        "Comfort": "Highest-priced researched options, most comfort and convenience",
    }
    scenarios = []
    for (i, j), labels in labelled.items():
        total = _total(req, transports[i], stays[j], flexible)
        scenarios.append(PlanScenario(
            label=" / ".join(labels),
            transport_mode=transports[i].mode,
            stay_type=stays[j].stay_type,
            total_estimated=round(total),
            fits_budget=total <= req.budget,
            difference_vs_selected=round(total - selected_total),
            note="; ".join(notes[l] for l in labels),
        ))
    order = {"Budget": 0, "Balanced": 1, "Comfort": 2}
    return sorted(scenarios, key=lambda s: min(order[l] for l in s.label.split(" / ")))


def what_if_savings(req: TripRequest, transports: list[TransportOption], stays: list[StayOption],
                    selected_t: int, selected_s: int, flexible: float) -> list[str]:
    multiplier = 1 + MISC_RATE
    tips = []
    if stays:
        cheapest = min(stays, key=lambda s: s.price_per_room_per_night)
        saving = (stay_cost(req, stays[selected_s]) - stay_cost(req, cheapest)) * multiplier
        if saving > 0:
            tips.append(f"Choosing the cheapest stay ({cheapest.stay_type}) would save about {saving:,.0f} {req.currency}.")
    if transports:
        cheapest = min(transports, key=lambda t: t.cost_per_person_round_trip)
        saving = (transport_cost(req, transports[selected_t]) - transport_cost(req, cheapest)) * multiplier
        if saving > 0:
            tips.append(f"Travelling by {cheapest.mode} instead would save about {saving:,.0f} {req.currency}.")
    if req.duration_days > 1 and stays:
        night = stays[selected_s].price_per_room_per_night * rooms(req)
        day = flexible / req.duration_days
        tips.append(f"Making the trip one day shorter would save about {(night + day) * multiplier:,.0f} {req.currency}.")
    return tips
