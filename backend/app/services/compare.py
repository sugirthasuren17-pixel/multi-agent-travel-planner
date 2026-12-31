from app.schemas.insights import CompareRow, DestinationComparison
from app.services.geocoding import geocode
from app.services.routing import get_route


def compare_destinations(state: dict) -> DestinationComparison:
    """Side-by-side comparison of every destination the research agent considered."""
    req = state["request"]
    selected = state.get("selected_destination")
    destinations = state.get("destinations", [])
    weather = {w.destination: w for w in state.get("weather", [])}
    origin = geocode(req.origin)

    rows: list[CompareRow] = []
    for d in destinations:
        distance = hours = quality = None
        if origin and d.latitude is not None and d.longitude is not None:
            route = get_route(origin["latitude"], origin["longitude"], d.latitude, d.longitude)
            distance, hours, quality = route.distance_km, route.duration_hours, route.data_quality
        w = weather.get(d.name)
        rows.append(CompareRow(
            name=d.name, country=d.country, region=d.region, is_selected=bool(selected and d.name == selected.name),
            suitability_score=d.suitability_score, why_it_fits=d.why_it_fits,
            daily_cost_per_person=d.typical_daily_cost_per_person,
            food_and_activities_estimate=round(d.typical_daily_cost_per_person * req.duration_days * req.travellers),
            distance_km=distance, drive_hours=hours, route_quality=quality,
            avg_high_c=w.avg_max_c if w else None, avg_low_c=w.avg_min_c if w else None,
            total_rain_mm=w.total_rain_mm if w else None, rainy_days=w.rainy_days if w else None,
            weather_risks=w.risks if w else [], weather_quality=w.data_quality if w else None,
            top_attractions=d.top_attractions[:3], hidden_gems=d.hidden_gems[:2], best_for=d.best_for, drawbacks=d.drawbacks,
            data_quality=d.data_quality,
        ))


    cur = req.currency
    highlights: list[str] = []

    if rows:
        evaluated = [r for r in rows if r.data_quality != "fallback"]

        if evaluated:
            best = max(evaluated, key=lambda r: r.suitability_score)
            highlights.append(
                f"Best overall fit: {best.name} ({best.suitability_score}/10)."
            )

        priced = [r for r in rows if r.daily_cost_per_person > 0]
        if len(priced) > 1:
            cheapest = min(priced, key=lambda r: r.daily_cost_per_person)
            highlights.append(
                f"Cheapest day to day: {cheapest.name}, about "
                f"{cheapest.daily_cost_per_person:,.0f} {cur} per person per day (AI estimate)."
            )

        near = [r for r in rows if r.distance_km is not None]
        if len(near) > 1:
            closest = min(near, key=lambda r: r.distance_km)
            highlights.append(
                f"Closest to {req.origin}: {closest.name}, about "
                f"{closest.distance_km:,.0f} km by road."
            )

        wet = [r for r in rows if r.total_rain_mm is not None]
        if len(wet) > 1:
            driest = min(wet, key=lambda r: r.total_rain_mm)
            highlights.append(
                f"Driest during your dates: {driest.name}, about "
                f"{driest.total_rain_mm:g} mm of rain."
            )

        if selected:
            highlights.append(f"Your plan is for {selected.name}.")

    notes = [
        "Daily costs cover food, local transport and activities, not accommodation or the journey. They are AI estimates."
    ]

    if any(r.weather_quality == "historical_estimate" for r in rows):
        notes.append(
            "Some weather figures are past conditions for the same dates, not a forecast."
        )

    if len(rows) < 2:
        notes.append(
            "Only one destination was researched, so there is nothing to compare yet."
        )

    return DestinationComparison(
        currency=cur,
        rows=rows,
        highlights=highlights,
        notes=notes,
    )
