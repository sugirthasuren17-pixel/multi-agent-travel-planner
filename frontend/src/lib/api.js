export const API_URL = "/api";

async function parse(res) {
  if (res.ok) return res.json();
  let detail = `HTTP ${res.status}`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") detail = body.detail;
    else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg).join("; ");
  } catch {
    /* not JSON, keep the HTTP status */
  }
  throw new Error(detail);
}

const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const enc = encodeURIComponent;

export const getHealth = async () => parse(await fetch(`${API_URL}/health`));
export const startJob = async (request) => parse(await fetch(`${API_URL}/trips/jobs`, json("POST", request)));
export const getJob = async (jobId) => parse(await fetch(`${API_URL}/trips/jobs/${enc(jobId)}`));
export const getPlan = async (planId) => parse(await fetch(`${API_URL}/trips/${enc(planId)}`));
export const getTripMap = async (planId) => parse(await fetch(`${API_URL}/trips/${enc(planId)}/map`));
export const getCompare = async (planId) => parse(await fetch(`${API_URL}/trips/${enc(planId)}/compare`));
export const getExplain = async (planId) => parse(await fetch(`${API_URL}/trips/${enc(planId)}/explain`));
export const getChat = async (planId) => parse(await fetch(`${API_URL}/trips/${enc(planId)}/chat`));
export const sendChat = async (planId, message) =>
  parse(await fetch(`${API_URL}/trips/${enc(planId)}/chat`, json("POST", { message })));

// Sensible starting values for the planning form.
export function defaultTripForm() {
  const day = (offset) => {
    const d = new Date();
    d.setDate(d.getDate() + offset);
    return d.toISOString().slice(0, 10);
  };
  return {
    origin: "Chennai, India",
    destination: "",
    start_date: day(7),
    end_date: day(10),
    budget: 40000,
    currency: "INR",
    travellers: 2,
    interests: ["nature", "food", "culture"],
    accommodation_pref: "mid-range",
    transport_pref: "train or bus",
    special_requirements: "",
  };
}

// Synchronous planning (waits for the whole run). Kept for the map page's "plan a live trip" button.
export const planTrip = async (request) => parse(await fetch(`${API_URL}/trips/plan`, json("POST", request)));

export function defaultTripRequest() {
  const form = defaultTripForm();
  return { ...form, destination: null, special_requirements: "" };
}

export const listTrips = async () => parse(await fetch(`${API_URL}/trips`));
export const renameTrip = async (planId, title) =>
  parse(await fetch(`${API_URL}/trips/${enc(planId)}`, json("PATCH", { title })));
export const duplicateTrip = async (planId) =>
  parse(await fetch(`${API_URL}/trips/${enc(planId)}/duplicate`, { method: "POST" }));
export const deleteTrip = async (planId) => {
  const res = await fetch(`${API_URL}/trips/${enc(planId)}`, { method: "DELETE" });
  if (!res.ok) await parse(res); // reports the server's message
};
export const pdfUrl = (planId) => `${API_URL}/trips/${enc(planId)}/pdf`;
