export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function parse(res) {
  if (res.ok) return res.json();
  let detail = `HTTP ${res.status}`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") detail = body.detail;
    else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg).join("; ");
  } catch {
    /* the reply was not JSON, keep the HTTP status */
  }
  throw new Error(detail);
}

export async function getHealth() {
  return parse(await fetch(`${API_URL}/health`));
}

export async function planTrip(request) {
  return parse(
    await fetch(`${API_URL}/trips/plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    }),
  );
}

export async function getTripMap(planId) {
  return parse(await fetch(`${API_URL}/trips/${encodeURIComponent(planId)}/map`));
}

// A ready-made request so the map page can plan a live trip before the full planning form exists (Phase 9).
export function defaultTripRequest() {
  const day = (offset) => {
    const d = new Date();
    d.setDate(d.getDate() + offset);
    return d.toISOString().slice(0, 10);
  };
  return {
    origin: "Chennai, India",
    start_date: day(7),
    end_date: day(10),
    budget: 40000,
    currency: "INR",
    travellers: 2,
    interests: ["nature", "food", "culture"],
    accommodation_pref: "mid-range",
    transport_pref: "train or bus",
  };
}
