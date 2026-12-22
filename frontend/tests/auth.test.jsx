import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import LoginPage from "../src/pages/LoginPage";
import RequireAuth from "../src/components/RequireAuth";
import { getToken, setToken, validateCredentials } from "../src/lib/auth";
import { listTrips } from "../src/lib/api";

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.restoreAllMocks());

function respond(body, status = 200) {
  return { ok: status < 400, status, json: async () => body };
}

describe("credential checks", () => {
  it("catches a bad email, a short new password and a missing password", () => {
    expect(validateCredentials("not-an-email", "whatever", "signin")).toMatch(/valid email/);
    expect(validateCredentials("a@b.co", "short", "register")).toMatch(/at least 8/);
    expect(validateCredentials("a@b.co", "", "signin")).toMatch(/Enter your password/);
    expect(validateCredentials("a@b.co", "long-enough", "register")).toBeNull();
  });
});

describe("sign-in page", () => {
  const renderLogin = (route = "/login") =>
    render(
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/trips" element={<p>my trips page</p>} />
          <Route path="/plan" element={<p>plan page</p>} />
        </Routes>
      </MemoryRouter>,
    );

  it("shows the server's message for wrong details and stays on the page", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(respond({ detail: "Email or password is incorrect." }, 401));
    const user = userEvent.setup();
    renderLogin();
    await user.type(screen.getByLabelText("Email"), "alice@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect.");
    expect(getToken()).toBeNull();
  });

  it("saves the token and goes to My trips on success", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(respond({ token: "tok-123", user: { id: "u1", email: "alice@example.com" } }));
    const user = userEvent.setup();
    renderLogin();
    await user.type(screen.getByLabelText("Email"), "alice@example.com");
    await user.type(screen.getByLabelText("Password"), "correct-horse");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("my trips page")).toBeInTheDocument();
    expect(getToken()).toBe("tok-123");
  });

  it("creates an account in the register tab", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond({ token: "tok-new", user: { id: "u2", email: "new@example.com" } }));
    const user = userEvent.setup();
    renderLogin();
    await user.click(screen.getByRole("tab", { name: "Create account" }));
    await user.type(screen.getByLabelText("Email"), "new@example.com");
    await user.type(screen.getByLabelText("Password"), "long-enough");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(fetchMock.mock.calls[0][0]).toBe("/api/auth/register"));
    expect(getToken()).toBe("tok-new");
  });

  it("returns the visitor to the page they asked for", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(respond({ token: "t", user: { id: "u", email: "a@b.co" } }));
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={[{ pathname: "/login", state: { from: "/plan" } }]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/plan" element={<p>plan page</p>} />
        </Routes>
      </MemoryRouter>,
    );
    await user.type(screen.getByLabelText("Email"), "a@b.co");
    await user.type(screen.getByLabelText("Password"), "correct-horse");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("plan page")).toBeInTheDocument();
  });
});

describe("protected pages", () => {
  it("sends a visitor who is not signed in to the sign-in page", () => {
    render(
      <MemoryRouter initialEntries={["/trips"]}>
        <Routes>
          <Route path="/trips" element={<RequireAuth><p>secret trips</p></RequireAuth>} />
          <Route path="/login" element={<p>sign in here</p>} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText("sign in here")).toBeInTheDocument();
    expect(screen.queryByText("secret trips")).toBeNull();
  });

  it("shows the page to a signed-in visitor", () => {
    setToken("tok");
    render(
      <MemoryRouter initialEntries={["/trips"]}>
        <Routes>
          <Route path="/trips" element={<RequireAuth><p>secret trips</p></RequireAuth>} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText("secret trips")).toBeInTheDocument();
  });
});

describe("requests carry the sign-in", () => {
  it("sends the bearer token once signed in, and nothing before", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond({ trips: [] }));
    await listTrips();
    expect(fetchMock.mock.calls[0]).toEqual(["/api/trips"]);
    setToken("tok-abc");
    await listTrips();
    expect(fetchMock.mock.calls[1][1].headers.Authorization).toBe("Bearer tok-abc");
  });

  it("reports a 401 with its status so pages can ask the visitor to sign in again", async () => {
    setToken("expired");
    vi.spyOn(globalThis, "fetch").mockResolvedValue(respond({ detail: "Please sign in to continue." }, 401));
    await expect(listTrips()).rejects.toMatchObject({ status: 401, message: "Please sign in to continue." });
  });
});
