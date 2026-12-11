# Users Page Overrides

> **PROJECT:** Northstar
> **Written:** 2026-11-29 (CC-02 T7, by hand from the built components – describes what is built)
> **Page Type:** Admin data table + create/edit dialog

> ⚠️ **IMPORTANT:** Rules in this file **override** the Master file (`design-system/northstar/MASTER.md`).
> Only deviations from the Master are documented here. For all other rules, refer to the Master.

---

## Page-Specific Rules

### Layout Overrides

- Sidebar entry **Users** is rendered only for `ADMIN` (hidden, not disabled, for other roles).
- Toolbar: search "Search name, email, or department" + role filter (All roles / each role) + status filter (All statuses / Active / Inactive) + **Create new user**.
- Table columns: **Name · Email · Role · Department · Status · Actions**. Same sticky header style as Suppliers. `PaginationBar` below.
- Empty / loading states: "No users found." / "Loading users...".

### Spacing Overrides

- **Content Density:** High – table cells `px-4 py-3`.

### Typography Overrides

- No overrides – use Master typography.

### Color Overrides

- Status badges use success / muted tokens. No new colours.

### Component Overrides

- **Row actions:** Edit, **Activate** / **Deactivate**. The signed-in Admin's own Deactivate is disabled with the reason "You cannot deactivate your own account" (server also returns `409 SELF_DEACTIVATION_FORBIDDEN`).
- **User dialog** (`UserModal`): "Create New User" / edit; full name, email (format checked inline), role, department, active; create needs "Initial password *" (min 8 characters); edit offers "Reset password (optional)" with "Leave blank to keep existing password".
- Removing one's own ADMIN role is refused by the server (`409 SELF_ROLE_CHANGE_FORBIDDEN`) and shown inline.

---

## Page-Specific Components

- `components/users/UsersView.tsx`, `components/users/UserModal.tsx`; `common/PaginationBar`.

## Accessibility (built)

- Search and filters have accessible names ("Search users", "Filter user role", "Filter user status").
- See [dialogs.md](dialogs.md) for the user dialog's known focus-trap gap.

## Recommendations

- Passwords are never displayed or logged; keep the reset field empty by default.
