import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../api";
import { ApiError } from "../api";
import { UsersView } from "../components/users/UsersView";
import { WorkspacePage } from "../pages/WorkspacePage";

const ADMIN_USER: api.AdminUser = {
  id: "u-admin",
  full_name: "Admin",
  email: "admin@northstar.test",
  role: "ADMIN",
  department: "IT",
  active: true,
  created_at: "2026-09-01T09:00:00Z",
  updated_at: "2026-09-01T09:00:00Z",
};

const MEERA_USER: api.AdminUser = {
  id: "u1",
  full_name: "Meera Iyer",
  email: "meera.iyer@northstar.test",
  role: "PROCUREMENT",
  department: "Procurement",
  active: true,
  created_at: "2026-09-01T09:00:00Z",
  updated_at: "2026-09-01T09:00:00Z",
};

const INACTIVE_USER: api.AdminUser = {
  id: "u9",
  full_name: "Liam Carter",
  email: "liam.carter@northstar.test",
  role: "SECURITY",
  department: null,
  active: false,
  created_at: "2026-10-01T09:00:00Z",
  updated_at: "2026-10-05T09:00:00Z",
};

function renderWithQueryClient(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

function getRowByEmail(email: string): HTMLElement {
  const row = screen.getByText(email).closest("tr");
  if (!row) {
    throw new Error(`Expected table row for ${email}`);
  }
  return row;
}

describe("Admin Users management UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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
    vi.spyOn(api, "fetchAdminUsers").mockResolvedValue({
      items: [ADMIN_USER, MEERA_USER, INACTIVE_USER],
      page: 1,
      size: 25,
      total: 3,
    });
  });

  it("shows Users tab only to ADMIN and opens UsersView", async () => {
    const user = userEvent.setup();

    const { unmount } = renderWithQueryClient(
      <WorkspacePage user={MEERA_USER} onSignOut={vi.fn()} />,
    );
    await screen.findByRole("button", { name: "Workspace" });
    expect(screen.queryByRole("button", { name: "Users" })).not.toBeInTheDocument();
    unmount();

    renderWithQueryClient(
      <WorkspacePage user={ADMIN_USER} onSignOut={vi.fn()} />,
    );
    const usersBtn = await screen.findByRole("button", { name: "Users" });
    await user.click(usersBtn);

    expect(await screen.findByRole("heading", { name: "Users" })).toBeInTheDocument();
    expect(await screen.findByText("meera.iyer@northstar.test")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/users");
  });

  it("searches, filters by role/status, creates a user, and displays duplicate email errors", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(api, "fetchAdminUsers");
    const createSpy = vi
      .spyOn(api, "createAdminUser")
      .mockRejectedValueOnce(
        new ApiError(409, "USER_EMAIL_DUPLICATE", "A user with this email already exists."),
      )
      .mockResolvedValueOnce({
        id: "u10",
        full_name: "Priya Nair",
        email: "priya.nair@northstar.test",
        role: "FINANCE",
        department: "FP&A",
        active: true,
        created_at: "2026-11-28T10:00:00Z",
        updated_at: "2026-11-28T10:00:00Z",
      });

    renderWithQueryClient(<UsersView currentUserId={ADMIN_USER.id} />);
    await screen.findByText("Meera Iyer");

    // Search + filters
    await user.type(screen.getByLabelText("Search users"), "meera");
    await user.selectOptions(screen.getByLabelText("Filter user role"), "PROCUREMENT");
    await user.selectOptions(screen.getByLabelText("Filter user status"), "ACTIVE");

    await waitFor(() =>
      expect(fetchSpy).toHaveBeenLastCalledWith({
        q: "meera",
        role: "PROCUREMENT",
        active: true,
        page: 1,
        size: 25,
      }),
    );

    // Open New user modal
    await user.click(screen.getByRole("button", { name: "New user" }));
    const dialog = await screen.findByRole("dialog", { name: "Create new user" });

    await user.type(within(dialog).getByLabelText("Full name *"), "Priya Nair");
    await user.type(within(dialog).getByLabelText("Work email *"), "Priya.Nair@Northstar.test");
    await user.selectOptions(within(dialog).getByLabelText("Role *"), "FINANCE");
    await user.type(within(dialog).getByLabelText("Department"), "FP&A");
    await user.type(within(dialog).getByLabelText("Initial password *"), "Northstar#2026");

    // First attempt hits 409 error inline without closing dialog
    await user.click(within(dialog).getByRole("button", { name: "Create user" }));
    expect(
      await within(dialog).findByText("A user with this email already exists."),
    ).toBeInTheDocument();

    // Retry succeeds and closes modal
    await user.click(within(dialog).getByRole("button", { name: "Create user" }));
    await waitFor(() =>
      expect(createSpy).toHaveBeenLastCalledWith({
        full_name: "Priya Nair",
        email: "priya.nair@northstar.test",
        role: "FINANCE",
        department: "FP&A",
        password: "Northstar#2026",
        active: true,
      }),
    );
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
  });

  it("edits an existing user without overwriting password when blank and blocks self-deactivation", async () => {
    const user = userEvent.setup();
    const updateSpy = vi.spyOn(api, "updateAdminUser").mockResolvedValue({
      ...MEERA_USER,
      full_name: "Meera K. Iyer",
      department: "Strategic Procurement",
    });

    renderWithQueryClient(<UsersView currentUserId={ADMIN_USER.id} />);
    await screen.findByText("Meera Iyer");

    // Admin's own Deactivate button is disabled
    const adminRow = getRowByEmail("admin@northstar.test");
    expect(within(adminRow).getByRole("button", { name: "Deactivate" })).toBeDisabled();

    // Edit Meera (leave password blank)
    const meeraRow = getRowByEmail("meera.iyer@northstar.test");
    await user.click(within(meeraRow).getByRole("button", { name: "Edit" }));

    const dialog = await screen.findByRole("dialog", { name: "Edit user Meera Iyer" });
    const nameInput = within(dialog).getByLabelText("Full name *");
    await user.clear(nameInput);
    await user.type(nameInput, "Meera K. Iyer");

    const deptInput = within(dialog).getByLabelText("Department");
    await user.clear(deptInput);
    await user.type(deptInput, "Strategic Procurement");

    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(updateSpy).toHaveBeenCalledWith("u1", {
        full_name: "Meera K. Iyer",
        email: "meera.iyer@northstar.test",
        role: "PROCUREMENT",
        department: "Strategic Procurement",
        password: undefined,
        active: true,
      }),
    );
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );

    // Quick Activate button on inactive user triggers PATCH { active: true }
    const liamRow = getRowByEmail("liam.carter@northstar.test");
    await user.click(within(liamRow).getByRole("button", { name: "Activate" }));
    await waitFor(() =>
      expect(updateSpy).toHaveBeenCalledWith("u9", { active: true }),
    );
  });

  it("displays inline email format validation errors in UserModal before calling API", async () => {
    const user = userEvent.setup();
    const createSpy = vi.spyOn(api, "createAdminUser");

    renderWithQueryClient(<UsersView currentUserId={ADMIN_USER.id} />);
    await screen.findByText("Meera Iyer");

    await user.click(screen.getByRole("button", { name: "New user" }));
    const dialog = await screen.findByRole("dialog", { name: "Create new user" });

    await user.type(within(dialog).getByLabelText("Full name *"), "Sam Patel");
    const emailInput = within(dialog).getByLabelText("Work email *");
    await user.type(emailInput, "sam@nodot");
    await user.type(within(dialog).getByLabelText("Initial password *"), "Northstar#2026");
    await user.click(within(dialog).getByRole("button", { name: "Create user" }));

    expect(createSpy).not.toHaveBeenCalled();
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByRole("alert")).toHaveTextContent(
      "Please enter a valid email address",
    );
  });

  it("displays inline mandatory errors in UserModal when required fields are left blank on blur", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(<UsersView currentUserId={ADMIN_USER.id} />);
    await screen.findByText("Meera Iyer");

    await user.click(screen.getByRole("button", { name: "New user" }));
    const dialog = await screen.findByRole("dialog", { name: "Create new user" });

    const nameInput = within(dialog).getByLabelText("Full name *");
    const emailInput = within(dialog).getByLabelText("Work email *");
    const passwordInput = within(dialog).getByLabelText("Initial password *");

    await user.click(nameInput);
    await user.tab();
    expect(nameInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByText("Full name is required.")).toBeInTheDocument();

    await user.click(emailInput);
    await user.tab();
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByText("Work email is required.")).toBeInTheDocument();

    await user.click(passwordInput);
    await user.tab();
    expect(passwordInput).toHaveAttribute("aria-invalid", "true");
    expect(within(dialog).getByText("Initial password is required.")).toBeInTheDocument();
  });

  it("lazily fetches user pages on demand and supports changing rows per page", async () => {
    const user = userEvent.setup();
    const manyUsers: api.AdminUser[] = Array.from({ length: 28 }, (_, idx) => ({
      id: `user-${idx + 1}`,
      full_name: `User ${String(idx + 1).padStart(2, "0")}`,
      email: `user${idx + 1}@northstar.test`,
      role: "BUSINESS_OWNER",
      department: "Operations",
      active: true,
      created_at: "2026-09-01T09:00:00Z",
      updated_at: "2026-09-01T09:00:00Z",
    }));

    const fetchSpy = vi
      .spyOn(api, "fetchAdminUsers")
      .mockImplementation(async (params = {}) => {
        const page = params.page ?? 1;
        const size = params.size ?? 25;
        const start = (page - 1) * size;
        return {
          items: manyUsers.slice(start, start + size),
          page,
          size,
          total: manyUsers.length,
        };
      });

    renderWithQueryClient(<UsersView currentUserId={ADMIN_USER.id} />);

    await screen.findByText("User 01");
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("User 26")).not.toBeInTheDocument();
    expect(screen.getByText("Showing 1–25 of 28 users")).toBeInTheDocument();

    const pagination = screen.getByRole("navigation", {
      name: "Table pagination",
    });

    await user.click(within(pagination).getByRole("button", { name: "Page 2" }));
    expect(await screen.findByText("User 26")).toBeInTheDocument();
    expect(screen.queryByText("User 01")).not.toBeInTheDocument();
    expect(fetchSpy).toHaveBeenLastCalledWith({
      q: undefined,
      role: undefined,
      active: undefined,
      page: 2,
      size: 25,
    });
    expect(screen.getByText("Showing 26–28 of 28 users")).toBeInTheDocument();

    await user.selectOptions(
      within(pagination).getByLabelText("Rows per page"),
      "10",
    );
    await waitFor(() =>
      expect(fetchSpy).toHaveBeenLastCalledWith({
        q: undefined,
        role: undefined,
        active: undefined,
        page: 1,
        size: 10,
      }),
    );
    expect(await screen.findByText("User 01")).toBeInTheDocument();
    expect(screen.queryByText("User 11")).not.toBeInTheDocument();
    expect(screen.getByText("Showing 1–10 of 28 users")).toBeInTheDocument();
  });
});
