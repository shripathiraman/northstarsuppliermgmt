import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { App } from "../App";

const MEERA: api.UserSummary = {
  id: "u1",
  full_name: "Meera Iyer",
  email: "meera.iyer@northstar.test",
  role: "PROCUREMENT",
  department: "Procurement",
};

function renderApp() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <App />
    </QueryClientProvider>,
  );
}

describe("App session restoration across page refresh", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    api.setAccessToken(null);
    vi.spyOn(api, "fetchWorkspaceSummary").mockResolvedValue({
      as_of: "2026-11-28",
      due_soon: 0,
      awaiting_me: 0,
      at_risk: 0,
    });
    vi.spyOn(api, "fetchContracts").mockResolvedValue({
      items: [],
      page: 1,
      size: 25,
      total: 0,
    });
  });

  it("shows LoginPage immediately when no token is stored", () => {
    const fetchMeSpy = vi.spyOn(api, "fetchMe");
    renderApp();

    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(fetchMeSpy).not.toHaveBeenCalled();
  });

  it("restores signed-in session from sessionStorage when fetchMe succeeds and clears token on sign out", async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem("northstar_access_token", "valid-jwt");
    vi.spyOn(api, "fetchMe").mockResolvedValueOnce(MEERA);

    renderApp();

    const profileBtn = await screen.findByRole("button", { name: "Profile" });
    expect(screen.queryByRole("heading", { name: "Sign in" })).not.toBeInTheDocument();

    await user.click(profileBtn);
    expect(screen.getByText("Meera Iyer")).toBeInTheDocument();
    expect(screen.getByText("Procurement")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sign out" }));

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(window.sessionStorage.getItem("northstar_access_token")).toBeNull();
    expect(window.location.pathname).toBe("/");
  });

  it("preserves /suppliers route across session restoration on refresh", async () => {
    window.history.replaceState(null, "", "/suppliers");
    window.sessionStorage.setItem("northstar_access_token", "valid-jwt");
    vi.spyOn(api, "fetchMe").mockResolvedValueOnce(MEERA);
    vi.spyOn(api, "fetchSuppliers").mockResolvedValueOnce({
      items: [],
      page: 1,
      size: 25,
      total: 0,
    });

    renderApp();

    expect(await screen.findByRole("heading", { name: "Suppliers" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/suppliers");
  });

  it("returns to LoginPage with session notice when stored token fails validation (401)", async () => {
    window.sessionStorage.setItem("northstar_access_token", "expired-jwt");
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "UNAUTHORIZED",
            message: "Your session has expired – please sign in again.",
            details: [],
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      ),
    );

    renderApp();

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument(),
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Your session has expired – please sign in again",
    );
    expect(window.sessionStorage.getItem("northstar_access_token")).toBeNull();
  });
});
