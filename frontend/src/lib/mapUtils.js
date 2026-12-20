export const DAY_COLORS = ["#ffb347", "#3dd6c6", "#ff6b6b", "#a78bfa", "#7ee787", "#60a5fa", "#f472b6"];

export const dayColor = (dayNumber) => DAY_COLORS[(dayNumber - 1) % DAY_COLORS.length];

export function formatDuration(minutes) {
  if (minutes == null) return "-";
  if (minutes < 60) return `${Math.round(minutes)} min`;
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return m ? `${h} h ${m} min` : `${h} h`;
}

export function formatKm(km) {
  if (km == null) return "-";
  return km < 10 ? `${km.toFixed(1)} km` : `${Math.round(km)} km`;
}

export const midpoint = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];

const toPoint = (item) => [item.latitude, item.longitude];

// Points the map should zoom to: one day's stops, or everything at the destination.
export function pointsForView(data, selectedDay) {
  if (!data) return [];
  if (selectedDay != null) {
    const day = data.days.find((d) => d.day_number === selectedDay);
    if (day && day.stops.length) return day.stops.map(toPoint);
  }
  const points = [];
  data.days.forEach((d) => d.stops.forEach((s) => points.push(toPoint(s))));
  data.attractions.forEach((p) => points.push(toPoint(p)));
  data.lodging.forEach((p) => points.push(toPoint(p)));
  if (!points.length && data.destination) points.push(toPoint(data.destination));
  return points;
}

// Points for the "whole route" view: origin to destination.
export function routeViewPoints(data) {
  if (!data) return [];
  if (data.trip_route && data.trip_route.coordinates.length) return data.trip_route.coordinates;
  return [data.origin, data.destination].filter(Boolean).map(toPoint);
}

export function tripTotals(data) {
  const routes = data.days.map((d) => d.route).filter(Boolean);
  return {
    km: routes.reduce((sum, r) => sum + r.distance_km, 0),
    minutes: routes.reduce((sum, r) => sum + r.duration_min, 0),
    stops: data.mapped_stops,
    activities: data.total_activities,
  };
}
