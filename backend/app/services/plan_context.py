
"""A compact text summary of the plan, so the chat assistant can answer from facts instead of guessing."""


def _money(value: float, currency: str) -> str:
    return f"{value:,.0f} {currency}"


def plan_context(state: dict) -> str:
    req = state["request"]
    cur = req.currency
    dest = state.get("selected_destination")

    lines = [
        f"TRIP: from {req.origin}, {req.start_date} to {req.end_date} ({req.duration_days} days), {req.travellers} traveller(s), "
        f"budget {_money(req.budget, cur)}. Interests: {', '.join(req.interests) or 'none given'}. "
        f"Transport preference: {req.transport_pref}. Stay preference: {req.accommodation_pref}.",
    ]

    if dest:
        lines.append(
            f"DESTINATION: {dest.name}, {dest.country}. "
            f"Why it fits: {dest.why_it_fits} "
            f"Drawbacks: {'; '.join(dest.drawbacks) or 'none listed'}."
        )

    others = [
        d for d in state.get("destinations", [])
        if not dest or d.name != dest.name
    ]

    if others:
        lines.append(
            "OTHER DESTINATIONS CONSIDERED: "
            + "; ".join(
                f"{d.name} ({'Not scored' if d.data_quality == 'fallback' else f'fit {d.suitability_score}/10'}, "
                f"about {d.typical_daily_cost_per_person:,.0f} {cur} per person per day, AI estimate)"
                for d in others
            )
        )

    budget = state.get("budget")
    transports = state.get("transport_options", [])
    stays = state.get("stay_options", [])

    if budget:
        if transports:
            t = transports[budget.selected_transport_index]
            lines.append(
                f"TRANSPORT CHOSEN: {t.mode}, about {t.duration_hours:g} h, "
                f"~{_money(t.cost_per_person_round_trip, cur)} per person round trip (estimate). "
                "Other options: "
                + "; ".join(
                    f"{o.mode} ~{_money(o.cost_per_person_round_trip, cur)}"
                    for i, o in enumerate(transports)
                    if i != budget.selected_transport_index
                )
            )

        if stays:
            s = stays[budget.selected_stay_index]
            lines.append(
                f"STAY CHOSEN: {s.stay_type} in {s.area}, "
                f"~{_money(s.price_per_room_per_night, cur)} per room per night "
                "(estimate, availability not checked). Other options: "
                + "; ".join(
                    f"{o.stay_type} ~{_money(o.price_per_room_per_night, cur)}"
                    for i, o in enumerate(stays)
                    if i != budget.selected_stay_index
                )
            )

        lines.append(
            f"BUDGET (estimates): transport {_money(budget.transport, cur)}, "
            f"accommodation {_money(budget.accommodation, cur)}, "
            f"food {_money(budget.food, cur)}, "
            f"activities {_money(budget.activities, cur)}, "
            f"local transport {_money(budget.local_transport, cur)}, "
            f"misc {_money(budget.miscellaneous, cur)}; "
            f"TOTAL {_money(budget.total_estimated, cur)} of {_money(budget.total_budget, cur)} "
            f"({'OVER budget' if budget.over_budget else _money(budget.remaining, cur) + ' remaining'})."
        )

        if budget.what_if:
            lines.append("WHAT-IF SAVINGS: " + " ".join(budget.what_if))

    weather = {w.destination: w for w in state.get("weather", [])}
    report = weather.get(dest.name) if dest else None

    if report:
        lines.append(
            f"WEATHER ({report.data_quality}): average high {report.avg_max_c} C, "
            f"low {report.avg_min_c} C, rain {report.total_rain_mm} mm "
            f"on {report.rainy_days} day(s). "
            f"Risks: {'; '.join(report.risks) or 'none'}."
        )

    for day in state.get("itinerary", []):
        acts = "; ".join(
            f"{a.time_slot}: {a.title} "
            f"({'indoor' if a.indoor else 'outdoor'}, "
            f"~{a.cost_per_person:,.0f} {cur} pp)"
            for a in day.activities
        )
        lines.append(
            f"DAY {day.day_number} ({day.day_date}, "
            f"{day.weather_note or 'weather unknown'}) "
            f"{day.theme}: {acts or 'no activities'}"
        )

    critic = state.get("critic")
    if critic:
        lines.append(
            f"CRITIC: {critic.summary} "
            + " ".join(
                f"[{i.severity}] {i.message}"
                for i in critic.issues
            )
        )

    lines.append(
        "DATA QUALITY: prices, durations and costs are AI estimates. "
        "Hotel availability and live prices were not checked. Nothing is booked."
    )

    return "\n".join(lines)
