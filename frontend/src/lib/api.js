import { clearToken, getToken, setToken } from "./auth";

// In development the Vite proxy serves the API at /api. In production set VITE_API_BASE to the backend's address.
export const API_URL = import.meta.env.VITE_API_BASE || "/api";

function authedFetch(url, options) {
  const token = getToken();
  if (!token) return options ? fetch(url, options) : fetch(url);
  return fetch(url, {
    ...(options ?? {}),
    headers: { ...(options?.headers ?? {}), Authorization: `Bearer ${token}` },
  });
}

async function parse(res) {
  if (res.ok) return res.status === 204 ? null : res.json();
  let detail = `HTTP ${res.status}`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") detail = body.detail;
    else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg).join("; ");
  } catch {
    /* not JSON, keep the HTTP status */
  }
  const error = new Error(detail);
  error.status = res.status;
  throw error;
}

const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const enc = encodeURIComponent;

// ---------- accounts ----------
function keepSession(body) {
  setToken(body.token);
  return body.user;
}
export const register = async (email, password) =>
  keepSession(await parse(await fetch(`${API_URL}/auth/register`, json("POST", { email: email.trim(), password }))));
export const login = async (email, password) =>
  keepSession(await parse(await fetch(`${API_URL}/auth/login`, json("POST", { email: email.trim(), password }))));
export const signOut = () => clearToken();

// ---------- the app ----------
export const getHealth = async () => parse(await authedFetch(`${API_URL}/health`));
export const startJob = async (request) => parse(await authedFetch(`${API_URL}/trips/jobs`, json("POST", request)));
export const getJob = async (jobId) => parse(await authedFetch(`${API_URL}/trips/jobs/${enc(jobId)}`));
export const getPlan = async (planId) => parse(await authedFetch(`${API_URL}/trips/${enc(planId)}`));
export const getTripMap = async (planId) => parse(await authedFetch(`${API_URL}/trips/${enc(planId)}/map`));
export const getCompare = async (planId) => parse(await authedFetch(`${API_URL}/trips/${enc(planId)}/compare`));
export const getExplain = async (planId) => parse(await authedFetch(`${API_URL}/trips/${enc(planId)}/explain`));
export const getChat = async (planId) => parse(await authedFetch(`${API_URL}/trips/${enc(planId)}/chat`));
export const sendChat = async (planId, message) =>
  parse(await authedFetch(`${API_URL}/trips/${enc(planId)}/chat`, json("POST", { message })));
export const planTrip = async (request) => parse(await authedFetch(`${API_URL}/trips/plan`, json("POST", request)));
export const listTrips = async () => parse(await authedFetch(`${API_URL}/trips`));
export const renameTrip = async (planId, title) =>
  parse(await authedFetch(`${API_URL}/trips/${enc(planId)}`, json("PATCH", { title })));
export const duplicateTrip = async (planId) =>
  parse(await authedFetch(`${API_URL}/trips/${enc(planId)}/duplicate`, { method: "POST" }));
export const deleteTrip = async (planId) => parse(await authedFetch(`${API_URL}/trips/${enc(planId)}`, { method: "DELETE" }));
export const pdfUrl = (planId) => `${API_URL}/trips/${enc(planId)}/pdf`;

export async function downloadPdf(planId, fallbackTitle = "") {
  const res = await authedFetch(pdfUrl(planId));
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg).join("; ");
    } catch {
      /* not JSON, keep HTTP status */
    }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }

  const blob = await res.blob();
  const disposition = res.headers.get("content-disposition") || "";
  const match = disposition.match(/filename\*?=(?:UTF-8''|")?([^";\r\n]+)/i);
  const safeBase = (fallbackTitle || `trip-${planId}`)
    .toLowerCase()
    .replace(/[^a-z0-9-_]+/gi, "-")
    .replace(/^-+|-+$/g, "");
  const filename = match?.[1] ? decodeURIComponent(match[1].replace(/"/g, "")) : `${safeBase || "trip"}.pdf`;

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename.endsWith(".pdf") ? filename : `${filename}.pdf`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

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

// A ready-made request for the map page's "plan a live trip" button.
export function defaultTripRequest() {
  return { ...defaultTripForm(), destination: null, special_requirements: "" };
}