"""Turns a finished plan into everything the map needs: markers, routes and distances."""
from app.graph.state import TripState
from app.schemas.map import DayMap, MapPoint, MapStop, TripMapData
from app.services.geocoding import geocode
from app.services.routing import get_route_line


def build_map_data(state: TripState) -> TripMapData:
    req = state["request"]
    dest = state.get("selected_destination")
    data = TripMapData()

    if dest is None or dest.latitude is None or dest.longitude is None:
        data.notes.append("The destination has no coordinates, so there is nothing to show on the map.")
        return data

    data.destination = MapPoint(name=dest.name, latitude=dest.latitude, longitude=dest.longitude)
    origin_geo = geocode(req.origin)
    if origin_geo:
        data.origin = MapPoint(name=req.origin, latitude=origin_geo["latitude"], longitude=origin_geo["longitude"])
        data.trip_route = get_route_line([(origin_geo["latitude"], origin_geo["longitude"]), (dest.latitude, dest.longitude)])

    places = state.get("places", {})
    data.attractions = list(places.get("attractions", []))
    data.lodging = list(places.get("lodging", []))

    for day in state.get("itinerary", []):
        stops = []
        for activity in day.activities:
            data.total_activities += 1
            if activity.latitude is None or activity.longitude is None:
                continue
            stops.append(MapStop(
                order=len(stops) + 1, title=activity.title, time_slot=activity.time_slot,
                latitude=activity.latitude, longitude=activity.longitude, place_name=activity.place_name,
                cost_per_person=activity.cost_per_person, indoor=activity.indoor, duration_hours=activity.duration_hours,
            ))
        data.mapped_stops += len(stops)
        route = get_route_line([(s.latitude, s.longitude) for s in stops]) if len(stops) >= 2 else None
        data.days.append(DayMap(
            day_number=day.day_number, date=day.day_date.isoformat(), theme=day.theme, stops=stops, route=route,
            unmapped=len(day.activities) - len(stops),
        ))

    if data.total_activities and data.mapped_stops < data.total_activities:
        data.notes.append(
            f"{data.mapped_stops} of {data.total_activities} activities could be placed on the map. "
            "The rest did not match a real OpenStreetMap place, so they are listed but not drawn."
        )
    if not data.attractions and not data.lodging:
        data.notes.append("No OpenStreetMap places were loaded for this destination (the service may have been busy).")
    return data
