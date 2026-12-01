# Workspace Page Overrides

> **PROJECT:** Northstar
> **Generated:** 2026-11-29 06:23:37
> **Page Type:** Dashboard / Data View

> ⚠️ **IMPORTANT:** Rules in this file **override** the Master file (`design-system/northstar/MASTER.md`).
> Only deviations from the Master are documented here. For all other rules, refer to the Master.

---

## Page-Specific Rules

### Layout Overrides

- **Max Width:** 1400px or full-width
- **Grid:** 12-column grid for data flexibility
- **Sections:** Hero (Video/Mission) > Solutions by Industry > Solutions by Role > Client Logos > Contact Sales

### Spacing Overrides

- **Content Density:** High — optimize for information display

### Typography Overrides

- No overrides — use Master typography

### Color Overrides

- **Strategy:** Corporate: Navy/Grey. High integrity. Conservative accents.

### Component Overrides

- Avoid: Wide tables breaking layout
- Avoid: Use arbitrary large z-index values

---

## Page-Specific Components

- `ContractListFilters` above the workspace grid: collapsible filter drawer (status & category chips, supplier & owner `SearchableSelect`, value range), `Owned by me` toggle, `Sort` & `Asc/Desc` controls, active filter chips with `Clear all`, and `Export CSV` button. Filter state syncs to the URL query string.
- `ContractList`: double-click or `Enter` on a row opens `/contracts/:id`.
- `ContractDetail`: includes **Open contract page** button alongside quick preview actions.

- **Notification bell** (`layout/NotificationBell.tsx`, CC-03): header, left of the profile button, same 36 px
  bordered square. Unread badge uses `--color-destructive` / `--color-on-destructive`, capped at "9+", `aria-hidden`
  (the button name carries the count: "Notifications, N unread"). Panel: `z-30` (same layer as the profile popover),
  `w-88` capped at `100vw - 2rem`, list max height `min(28rem, 70vh)`; non-modal `role="dialog"` closed by Escape or an
  outside click with focus returned to the bell. Unread rows: bold title, light accent tint, `sr-only` "Unread:" prefix.
  Clicking the contract reference filters the list by that reference and selects the contract.

---

## Recommendations

- Effects: Hover tooltips, chart zoom on click, row highlighting on hover, smooth filter animations, data loading spinners
- Responsive: Use horizontal scroll or card layout
- Layout: Define z-index scale system (10 20 30 50)
- CTA Placement: Contact Sales (Primary) + Login (Secondary)
