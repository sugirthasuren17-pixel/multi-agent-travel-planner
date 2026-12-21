import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import PlanTrip from "../src/pages/PlanTrip";
import LiveRun from "../src/pages/LiveRun";
import TripDashboard from "../src/pages/TripDashboard";
import ChatPanel from "../src/components/ChatPanel";
import BudgetCharts from "../src/components/BudgetCharts";
import { AgentLog, AgentRoster, rosterState } from "../src/components/AgentRoom";
import { money, toTripRequest, validateTripForm } from "../src/lib/format";
import { defaultTripForm } from "../src/lib/api";

afterEach(() => vi.restoreAllMocks());

// Routes the fetch mock by URL so each test only describes the replies it needs.
function mockApi(routes) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (url, options = {}) => {
    const method = options.method ?? "GET";
    const key = `${method} ${url}`;
    const match = Object.keys(routes).find((k) => key === k || (k.endsWith("*") && key.startsWith(k.slice(0, -1))));
    if (!match) return { ok: false, status: 404, json: async () => ({ detail: `no mock for ${key}` }) };
    const body = typeof routes[match] === "function" ? routes[match](options) : routes[match];
    const failed = body && typeof body === "object" && "detail" in body;
    return { ok: !failed, status: failed ? 404 : 200, json: async () => body };
  });
}

const BUDGET = {
  currency: "INR", total_budget: 40000, total_estimated: 31240, remaining: 8760, over_budget: false,
  transport: 1800, accommodation: 11400, food: 7600, activities: 3500, local_transport: 4100, miscellaneous: 2840,
  daily_costs: [{ day_number: 1, total: 5000 }, { day_number: 2, total: 6000 }],
  alternatives: [
    { label: "Budget", transport_mode: "Bus", stay_type: "Homestay", total_estimated: 25000, fits_budget: true, difference_vs_selected: -6240, note: "" },
    { label: "Comfort", transport_mode: "Flight", stay_type: "Resort", total_estimated: 52000, fits_budget: false, difference_vs_selected: 20760, note: "" },
  ],
  what_if: ["Choosing the cheapest stay would save about 8,580 INR."],
};

const PLAN = {
  plan_id: "p1", final_status: "approved",
  request: { origin: "Chennai, India", start_date: "2026-12-26", end_date: "2026-12-29", duration_days: 4, travellers: 2, currency: "INR", budget: 40000 },
  selected_destination: { name: "Puducherry, India", country: "India", suitability_score: 9 },
  budget: BUDGET,
  itinerary: [{ day_number: 1, day_date: "2026-12-26", theme: "Arrival day", weather_note: "Heavy drizzle", food_cost_per_person: 300, local_transport_cost_total: 200,
    activities: [{ time_slot: "morning", title: "Sri Aurobindo Ashram", duration_hours: 2, indoor: true, cost_per_person: 0, travel_minutes_from_previous: 0, place_name: "x" }] }],
  summary: { disclaimers: ["All prices are AI estimates."] },
  critic_history: [{}, {}],
  agent_log: [{ agent: "Travel Critic", status: "completed", message: "Approved", data_source: "rules", duration_ms: 0, timestamp: "t" }],
};

describe("form helpers", () => {
  it("flags every problem in the planning form", () => {
    const errors = validateTripForm({ ...defaultTripForm(), origin: "C", start_date: "2026-12-10", end_date: "2026-12-05", budget: 0, travellers: 25 });
    expect(Object.keys(errors).sort()).toEqual(["budget", "end_date", "origin", "travellers"]);
    expect(errors.end_date).toMatch(/on or after/);
  });

  it("rejects an end date one day before the start, even by a single day", () => {
    expect(validateTripForm({ ...defaultTripForm(), start_date: "2026-12-10", end_date: "2026-12-09" }).end_date).toMatch(/on or after/);
    expect(validateTripForm({ ...defaultTripForm(), start_date: "2026-12-10", end_date: "2026-12-10" })).toEqual({});
  });

  it("rejects trips longer than 31 days and accepts a valid form", () => {
    expect(validateTripForm({ ...defaultTripForm(), start_date: "2026-01-01", end_date: "2026-03-01" }).end_date).toMatch(/31 days/);
    expect(validateTripForm(defaultTripForm())).toEqual({});
  });

  it("converts form text into the API shape", () => {
    const body = toTripRequest({ ...defaultTripForm(), destination: "  ", budget: "30000", travellers: "3", special_requirements: " veg " });
    expect(body).toMatchObject({ destination: null, budget: 30000, travellers: 3, special_requirements: "veg" });
  });

  it("formats money in Indian grouping", () => {
    expect(money(31240, "INR")).toBe("₹31,240");
    expect(money(null)).toBe("-");
  });
});

describe("planning form", () => {
  const renderForm = () =>
    render(
      <MemoryRouter initialEntries={["/plan"]}>
        <Routes>
          <Route path="/plan" element={<PlanTrip />} />
          <Route path="/plan/:jobId" element={<p>live run page</p>} />
        </Routes>
      </MemoryRouter>,
    );

  it("shows errors and sends nothing when the form is invalid", async () => {
    const fetchMock = mockApi({});
    const user = userEvent.setup();
    renderForm();
    const end = screen.getByLabelText("End date");
    await user.clear(screen.getByLabelText("Total budget (INR)"));
    await user.type(screen.getByLabelText("Total budget (INR)"), "0");
    await user.click(screen.getByRole("button", { name: /Start planning/ }));
    expect(await screen.findByText("Enter a budget greater than zero.")).toBeInTheDocument();
    expect(end).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("starts a job and moves to the live page", async () => {
    const fetchMock = mockApi({ "POST /api/trips/jobs": { job_id: "j42" } });
    const user = userEvent.setup();
    renderForm();
    await user.click(screen.getByRole("button", { name: /Start planning/ }));
    expect(await screen.findByText("live run page")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => url === "/api/trips/jobs");
    expect(JSON.parse(call[1].body)).toMatchObject({ origin: "Chennai, India", budget: 40000, travellers: 2 });
  });

  it("shows the server's message if the job cannot start", async () => {
    mockApi({ "POST /api/trips/jobs": () => ({ detail: "Trips longer than 31 days are not supported yet" }) });
    const user = userEvent.setup();
    renderForm();
    await user.click(screen.getByRole("button", { name: /Start planning/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Trips longer");
  });
});

describe("agent control room", () => {
  const logs = [
    { agent: "Destination Research", status: "completed", message: "Found 3 destination(s)", duration_ms: 5200, timestamp: "1" },
    { agent: "Transportation", status: "failed", message: "Transport research unavailable", timestamp: "2" },
    { agent: "Itinerary Planning", status: "started", message: "Planning 4 day(s)", timestamp: "3" },
  ];

  it("shows each step with its status and source", () => {
    render(<AgentLog logs={logs} />);
    expect(screen.getByText("Found 3 destination(s)")).toBeInTheDocument();
    expect(screen.getByText("failed")).toBeInTheDocument();
    expect(screen.getByText("5s")).toBeInTheDocument();
  });

  it("works out each agent's state from its latest step", () => {
    expect(rosterState(logs, ["Destination Research"])).toBe("done");
    expect(rosterState(logs, ["Transportation"])).toBe("failed");
    expect(rosterState(logs, ["Itinerary Planning"])).toBe("working");
    expect(rosterState(logs, ["Travel Critic"])).toBe("waiting");
  });

  it("renders the roster with live states", () => {
    render(<AgentRoster logs={logs} />);
    const stateOf = (name) => screen.getByText(name).closest("li").dataset.state;
    expect(stateOf("Destination")).toBe("done");
    expect(stateOf("Transport")).toBe("failed");
    expect(stateOf("Critic")).toBe("waiting");
  });

  it("shows a finished job with a link to the trip", async () => {
    mockApi({ "GET /api/trips/jobs/j1*": { status: "done", plan_id: "p1", logs, stage: "Travel Critic", elapsed_seconds: 130 } });
    render(
      <MemoryRouter initialEntries={["/plan/j1"]}>
        <Routes><Route path="/plan/:jobId" element={<LiveRun />} /></Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Plan ready")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open your trip/ })).toHaveAttribute("href", "/trips/p1");
  });

  it("shows a failed job with the reason", async () => {
    mockApi({ "GET /api/trips/jobs/j2*": { status: "failed", error: "quota exhausted", logs: [], stage: "Starting", elapsed_seconds: 9 } });
    render(
      <MemoryRouter initialEntries={["/plan/j2"]}>
        <Routes><Route path="/plan/:jobId" element={<LiveRun />} /></Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("quota exhausted");
  });
});

describe("trip chat", () => {
  it("sends a question and shows the reply", async () => {
    mockApi({
      "GET /api/trips/p1/chat": { messages: [], can_undo: false },
      "POST /api/trips/p1/chat": () => ({ reply: "Day 3 has about 30 mm of rain.", action: "answer_question", changed: false, can_undo: false }),
    });
    const onChanged = vi.fn();
    const user = userEvent.setup();
    render(<ChatPanel planId="p1" onChanged={onChanged} />);
    await user.type(screen.getByLabelText("Message to the trip assistant"), "Will it rain?");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Day 3 has about 30 mm of rain.")).toBeInTheDocument();
    expect(onChanged).not.toHaveBeenCalled();
  });

  it("reloads the plan when the assistant changed it, and offers undo", async () => {
    mockApi({
      "GET /api/trips/p1/chat": { messages: [], can_undo: false },
      "POST /api/trips/p1/chat": { reply: "Budget set to 28,000 INR.", action: "change_budget", changed: true, can_undo: true },
    });
    const onChanged = vi.fn();
    const user = userEvent.setup();
    render(<ChatPanel planId="p1" onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Make it cheaper" }));
    expect(await screen.findByText("Budget set to 28,000 INR.")).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: /Undo/ })).toBeInTheDocument();
  });

  it("shows an error message without breaking the chat", async () => {
    mockApi({
      "GET /api/trips/p1/chat": { messages: [], can_undo: false },
      "POST /api/trips/p1/chat": () => ({ detail: "Plan not found. Plans are kept in memory until Phase 10." }),
    });
    const user = userEvent.setup();
    render(<ChatPanel planId="p1" />);
    await user.type(screen.getByLabelText("Message to the trip assistant"), "hi");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText(/Plan not found/)).toBeInTheDocument();
    expect(screen.getByLabelText("Message to the trip assistant")).toBeEnabled();
  });
});

describe("budget charts", () => {
  it("states the spend against the budget and lists scenarios", () => {
    render(<BudgetCharts budget={BUDGET} />);
    expect(screen.getByText(/of ₹40,000/)).toBeInTheDocument();
    expect(screen.getByText(/8,760 remaining/)).toBeInTheDocument();
    expect(screen.getByText(/Fits your budget/)).toBeInTheDocument();
    expect(screen.getByText(/Over your budget/)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "78");
  });

  it("says so clearly when over budget", () => {
    render(<BudgetCharts budget={{ ...BUDGET, over_budget: true, total_estimated: 43000, remaining: -3000 }} />);
    expect(screen.getByText(/Over budget by ₹3,000/)).toBeInTheDocument();
  });
});

describe("trip dashboard", () => {
  const renderDashboard = () =>
    render(
      <MemoryRouter initialEntries={["/trips/p1"]}>
        <Routes><Route path="/trips/:planId" element={<TripDashboard />} /></Routes>
      </MemoryRouter>,
    );

  it("loads the plan and shows the overview with estimates labelled", async () => {
    mockApi({ "GET /api/trips/p1": PLAN, "GET /api/trips/p1/chat": { messages: [], can_undo: false } });
    renderDashboard();
    expect(await screen.findByRole("heading", { name: "Puducherry" })).toBeInTheDocument();
    expect(screen.getByText("Estimated total")).toBeInTheDocument();
    expect(screen.getByText(/All prices are AI estimates/)).toBeInTheDocument();
    expect(screen.getByText(/Approved by the Critic/)).toBeInTheDocument();
  });

  it("switches to the itinerary and comparison tabs", async () => {
    mockApi({
      "GET /api/trips/p1": PLAN,
      "GET /api/trips/p1/chat": { messages: [], can_undo: false },
      "GET /api/trips/p1/compare": { highlights: ["Best overall fit: Puducherry (9/10)."], notes: ["AI estimates."], currency: "INR",
        rows: [{ name: "Puducherry", is_selected: true, suitability_score: 9, daily_cost_per_person: 1500, distance_km: 160, total_rain_mm: 20 }] },
    });
    const user = userEvent.setup();
    renderDashboard();
    await screen.findByRole("heading", { name: "Puducherry" });
    await user.click(screen.getByRole("tab", { name: "Itinerary" }));
    expect(screen.getByText("Arrival day")).toBeInTheDocument();
    expect(screen.getByText("Sri Aurobindo Ashram")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Compare" }));
    expect(await screen.findByText(/Best overall fit: Puducherry/)).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByText("Puducherry ★")).toBeInTheDocument();
  });

  it("shows a clear error for an unknown plan", async () => {
    mockApi({ "GET /api/trips/p1": () => ({ detail: "Plan not found." }) });
    renderDashboard();
    expect(await screen.findByRole("alert")).toHaveTextContent("Plan not found.");
  });
});
