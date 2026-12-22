import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import MyTrips from "../src/pages/MyTrips";
import { pdfUrl } from "../src/lib/api";

afterEach(() => vi.restoreAllMocks());

// A tiny fake server: each request is answered by the first route whose "METHOD /path" matches.
function fakeServer(routes) {
  const calls = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url, options = {}) => {
    const method = options.method ?? "GET";
    calls.push({ method, url, body: options.body ? JSON.parse(options.body) : null });
    const key = Object.keys(routes).find((k) => `${method} ${url}` === k);
    if (!key) return { ok: false, status: 500, json: async () => ({ detail: `no route for ${method} ${url}` }) };
    const body = typeof routes[key] === "function" ? routes[key](options) : routes[key];
    if (body === undefined) return { ok: true, status: 204, json: async () => ({}) };
    const failed = body && typeof body === "object" && "detail" in body;
    return { ok: !failed, status: failed ? 404 : 200, json: async () => body };
  });
  return calls;
}

const TRIP = (overrides = {}) => ({
  plan_id: "p1", title: "Puducherry, 26 Dec 2026", origin: "Chennai, India", destination: "Puducherry",
  start_date: "2026-12-26", end_date: "2026-12-29", budget: 40000, currency: "INR",
  final_status: "approved", created_at: "2026-12-20T10:00:00", updated_at: "2026-12-21T09:00:00", ...overrides,
});

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={["/trips"]}>
      <Routes>
        <Route path="/trips" element={<MyTrips />} />
        <Route path="/trips/:planId" element={<p>dashboard</p>} />
      </Routes>
    </MemoryRouter>,
  );

describe("My trips", () => {
  it("lists saved trips with their status and PDF link", async () => {
    fakeServer({ "GET /api/trips": { trips: [TRIP()] } });
    renderPage();
    expect(await screen.findByRole("heading", { name: "Puducherry, 26 Dec 2026" })).toBeInTheDocument();
    expect(screen.getByText(/Approved by the Critic/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download PDF of Puducherry, 26 Dec 2026" })).toHaveAttribute("href", "/api/trips/p1/pdf");
  });

  it("explains what to do when there are no trips", async () => {
    fakeServer({ "GET /api/trips": { trips: [] } });
    renderPage();
    expect(await screen.findByText("No saved trips yet")).toBeInTheDocument();
  });

  it("renames a trip and reloads the list", async () => {
    let title = "Puducherry, 26 Dec 2026";
    const calls = fakeServer({
      "GET /api/trips": () => ({ trips: [TRIP({ title })] }),
      "PATCH /api/trips/p1": (options) => {
        title = JSON.parse(options.body).title;
        return { plan_id: "p1", title };
      },
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Rename Puducherry, 26 Dec 2026" }));
    const input = screen.getByLabelText("New title");
    await user.clear(input);
    await user.type(input, "Beach week");
    await user.click(screen.getByRole("button", { name: "Save title" }));
    expect(await screen.findByRole("heading", { name: "Beach week" })).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH").body).toEqual({ title: "Beach week" });
  });

  it("does not save an empty title", async () => {
    const calls = fakeServer({ "GET /api/trips": { trips: [TRIP()] } });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Rename Puducherry, 26 Dec 2026" }));
    await user.clear(screen.getByLabelText("New title"));
    await user.click(screen.getByRole("button", { name: "Save title" }));
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("copies a trip", async () => {
    const calls = fakeServer({
      "GET /api/trips": { trips: [TRIP()] },
      "POST /api/trips/p1/duplicate": { plan_id: "p2" },
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Copy Puducherry, 26 Dec 2026" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Copied");
    expect(calls.some((c) => c.method === "POST" && c.url.endsWith("/duplicate"))).toBe(true);
  });

  it("deletes a trip only after confirmation", async () => {
    let trips = [TRIP(), TRIP({ plan_id: "p2", title: "Goa trip" })];
    const calls = fakeServer({
      "GET /api/trips": () => ({ trips }),
      "DELETE /api/trips/p1": () => {
        trips = trips.filter((t) => t.plan_id !== "p1");
        return undefined;
      },
    });
    const confirm = vi.spyOn(window, "confirm");
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Puducherry, 26 Dec 2026" });

    confirm.mockReturnValueOnce(false);
    await user.click(screen.getByRole("button", { name: "Delete Puducherry, 26 Dec 2026" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);

    confirm.mockReturnValueOnce(true);
    await user.click(screen.getByRole("button", { name: "Delete Puducherry, 26 Dec 2026" }));
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Puducherry, 26 Dec 2026" })).not.toBeInTheDocument());
    expect(screen.getByRole("heading", { name: "Goa trip" })).toBeInTheDocument();
    expect(confirm.mock.calls[0][0]).toMatch(/cannot be undone/);
  });

  it("shows the server's message when an action fails", async () => {
    fakeServer({
      "GET /api/trips": { trips: [TRIP()] },
      "POST /api/trips/p1/duplicate": { detail: "Trip not found." },
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Copy Puducherry, 26 Dec 2026" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Trip not found.");
  });

  it("builds the PDF address for a trip", () => {
    expect(pdfUrl("abc")).toBe("/api/trips/abc/pdf");
    const list = within(document.body);
    expect(list.queryByText("dashboard")).toBeNull();
  });
});
