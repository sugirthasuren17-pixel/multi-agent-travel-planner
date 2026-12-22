import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MapExplorer from "../src/pages/MapExplorer";
import sample from "../src/lib/sampleTrip.json";
import { formatDuration, formatKm, midpoint, pointsForView, routeViewPoints, tripTotals } from "../src/lib/mapUtils";

afterEach(() => vi.restoreAllMocks());

// jsdom has no layout engine, so give elements a size the way a browser would.
function withLayout() {
  Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, get: () => 900 });
  Object.defineProperty(HTMLElement.prototype, "clientHeight", { configurable: true, get: () => 700 });
}
function withoutLayout() {
  Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, get: () => 0 });
  Object.defineProperty(HTMLElement.prototype, "clientHeight", { configurable: true, get: () => 0 });
}

const renderPage = (url = "/map") =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <MapExplorer />
    </MemoryRouter>,
  );

describe("map utilities", () => {
  it("formats distances and durations", () => {
    expect(formatKm(3.456)).toBe("3.5 km");
    expect(formatKm(42.4)).toBe("42 km");
    expect(formatDuration(45)).toBe("45 min");
    expect(formatDuration(135)).toBe("2 h 15 min");
    expect(formatDuration(120)).toBe("2 h");
    expect(midpoint([0, 0], [2, 4])).toEqual([1, 2]);
  });

  it("chooses points to zoom to", () => {
    expect(pointsForView(sample, 1)).toHaveLength(3);
    expect(pointsForView(sample, null).length).toBeGreaterThan(9);
    expect(routeViewPoints(sample)[0]).toEqual([13.0827, 80.2707]);
    expect(pointsForView({ days: [], attractions: [], lodging: [], destination: { latitude: 1, longitude: 2 } }, null)).toEqual([[1, 2]]);
  });

  it("totals the day routes", () => {
    const t = tripTotals(sample);
    expect(t.stops).toBe(9);
    expect(t.km).toBeGreaterThan(0);
  });
});

describe("MapExplorer", () => {
  beforeEach(withLayout);

  it("does not crash if the map has no size yet", async () => {
    withoutLayout();
    renderPage();
    expect(screen.getByRole("heading", { name: "Puducherry" })).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByText("Arrival and French Quarter")); // asks the map to zoom
    expect(screen.getByText(/Zoom to day 1/)).toBeInTheDocument();
  });
  it("shows the sample trip with a day list", async () => {
    renderPage();
    expect(screen.getByRole("heading", { name: "Puducherry" })).toBeInTheDocument();
    expect(screen.getByText("Sample data")).toBeInTheDocument();
    expect(screen.getByText("Arrival and French Quarter")).toBeInTheDocument();
    expect(screen.getByText("Heritage and gardens")).toBeInTheDocument();
  });

  it("expands a day to show its stops and honest notes", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByText("Arrival and French Quarter"));
    const items = screen.getAllByRole("listitem");
    expect(items.some((li) => within(li).queryByText("Sri Aurobindo Ashram"))).toBe(true);
    expect(screen.getByText(/1 more activity has no map location/)).toBeInTheDocument();
    expect(screen.getByText(/Zoom to day 1/)).toBeInTheDocument();
  });

  it("toggles layers", async () => {
    const user = userEvent.setup();
    renderPage();
    const lodging = screen.getByRole("button", { name: /Lodging/ });
    expect(lodging).toHaveAttribute("aria-pressed", "true");
    await user.click(lodging);
    expect(lodging).toHaveAttribute("aria-pressed", "false");
  });

  it("loads a live plan from the API and labels it", async () => {
    const live = { ...sample, destination: { name: "Munnar, India", latitude: 10.09, longitude: 77.06 } };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue({ ok: true, json: async () => live });
    const user = userEvent.setup();
    renderPage();
    await user.type(screen.getByPlaceholderText(/Plan ID/), "abc123");
    await user.click(screen.getByRole("button", { name: "Load" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Munnar" })).toBeInTheDocument());
    expect(screen.getByText("Live plan")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/trips/abc123/map");
  });

  it("loads straight from a ?plan= link", async () => {
    const live = { ...sample, destination: { name: "Goa, India", latitude: 15.3, longitude: 74.0 } };
    vi.spyOn(globalThis, "fetch").mockResolvedValue({ ok: true, json: async () => live });
    renderPage("/map?plan=xyz");
    await waitFor(() => expect(screen.getByRole("heading", { name: "Goa" })).toBeInTheDocument());
  });

  it("plans a live trip as a background job and opens the live page", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue({ ok: true, json: async () => ({ job_id: "j9" }) });
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("button", { name: /Plan a live trip/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/trips/jobs", expect.objectContaining({ method: "POST" })));
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/trips/plan")).toBe(false); // no long blocking request
  });

  it("shows the server's message when the plan is missing", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({ ok: false, status: 404, json: async () => ({ detail: "Plan not found. Plans are kept in memory until Phase 10." }) });
    const user = userEvent.setup();
    renderPage();
    await user.type(screen.getByPlaceholderText(/Plan ID/), "nope");
    await user.click(screen.getByRole("button", { name: "Load" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Plan not found");
    expect(screen.getByText("Sample data")).toBeInTheDocument(); // the previous map stays usable
  });
});
