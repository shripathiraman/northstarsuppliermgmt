# Email Log Page Overrides

> **PROJECT:** Northstar
> **Written:** 2026-11-29 (CC-03 T6, by hand from the built components – describes what is built)
> **Page Type:** Read-only data table (simulated outbound email, Q81)

> ⚠️ **IMPORTANT:** Rules in this file **override** the Master file (`design-system/northstar/MASTER.md`).
> Only deviations from the Master are documented here. For all other rules, refer to the Master.

---

## Page-Specific Rules

### Layout Overrides

- Sidebar entry **Email log** (Lucide `Mail`) for **every** role; route `/email-log`.
- Card header: title "Simulated Email Log" and the subtitle "Simulated emails addressed to you. No real email is sent." (non-admin) or "All simulated emails visible to you. No real email is sent." (Admin).
- Table columns: **Sent · To · Subject (+ 2-line preview) · Contract · Event · Status · Dedupe key · ID**. Sticky header as in Users / Suppliers. `PaginationBar` below (25 per page default).
- Table has `min-w-240`; the card body scrolls horizontally on narrow screens (workspace rule: horizontal scroll, never a broken layout).
- Empty / loading / error: "No simulated emails yet." / "Loading email log..." / "Unable to load the email log.".

### Spacing Overrides

- **Content Density:** High – cells `px-4 py-3`, `text-xs`.

### Color Overrides

- No new colours. Event chip uses info (assigned, 90/60 reminder), warning (returned, 30-day reminder) and danger (escalation) tokens; status `SIMULATED` uses the neutral surface badge so it never reads as "delivered".

### Component Overrides

- **Run reminders** (primary button, Lucide `BellRing`) – rendered only for PROCUREMENT and ADMIN (hidden, not disabled, for others). While running: "Running..." and disabled. Result shown in a success `role="status"` banner: "Reminders run for <date>: n reminders, n escalations, n emails logged, n already sent."; failures in a `role="alert"` banner.
- `To` cell carries the recipient user ID in `title`; the `ID` cell shows the first 8 characters with the full UUID in `title`.

---

## Page-Specific Components

- `pages/EmailLogPage.tsx`; `common/PaginationBar`; event styles shared from `layout/NotificationBell.tsx` (`NOTIFICATION_EVENT_STYLES`).

## Accessibility (built)

- Table has an `sr-only` caption and `scope="col"` headers; times are `<time dateTime>`.
- `aria-busy` on the scroll region while fetching.
