# Suppliers Page Overrides

> **PROJECT:** Northstar
> **Written:** 2026-11-29 (CC-02 T7, by hand from the built components – describes what is built)
> **Page Type:** Data table + create/edit dialog

> ⚠️ **IMPORTANT:** Rules in this file **override** the Master file (`design-system/northstar/MASTER.md`).
> Only deviations from the Master are documented here. For all other rules, refer to the Master.

---

## Page-Specific Rules

### Layout Overrides

- Sidebar entry **Suppliers**, visible to every signed-in user; write actions only for Procurement and Admin.
- Toolbar: search "Search name or SUP code" + status filter (All statuses / Onboarding / Active / Blocked / Inactive) + risk filter (All risk / Low / Medium / High) + **New supplier** (write roles).
- Table columns: **Code · Name · Country · Category · Status · Risk · Contracts · ERP · Actions** (Actions only for write roles; clicking a row or pressing Enter opens Supplier 360 `/suppliers/:id`). Use a compact 980 px fixed table within a `min-w-0 overflow-auto` region: at 1280 px the table fits the content area, and at narrower widths only the table scrolls. Sticky header `bg-(--color-surface-subtle)`, `text-[11px] font-bold uppercase tracking-widest`. `PaginationBar` below.
- Empty / loading states: "No suppliers found." / "Loading suppliers...".

### Spacing Overrides

- **Content Density:** High – compact table cells `px-2.5 py-3`.

### Typography Overrides

- No overrides – use Master typography.

### Color Overrides

- **Unverified** badge (supplier without ERP reference) uses the warning extension tokens; title/tooltip "Entered manually – not linked to the ERP supplier master".
- Inactive status uses muted tokens. No new colours.

### Component Overrides

- **Row actions:** Edit, **Activate** / **Deactivate** (no delete).
- **ERP lookup panel** (`ErpLookupPanel`) at the top of the register dialog: heading "Look up in ERP (simulated)", input "Supplier name or ERP reference", **Search ERP** ("Searching..."), results list; records already registered are disabled as "Already registered as SUP-nnnn"; "No ERP supplier matches." when empty.
- **Outage:** error text plus "You can still enter the supplier manually; it will be marked Unverified." and a **Retry** button ([F10](../../../docs/06-Flows.md#f10-erp-supplier-lookup-incl-outage)).
- After choosing an ERP record the form shows "From ERP (simulated): name and country must stay as in the ERP supplier master."; without one: "Not from ERP: a supplier saved without an ERP reference is shown as Unverified." ([ADR-0006](../../../docs/adr/0006-erp-optional-simulated-master.md)).
- Country: searchable ISO 3166-1 alpha-2 dropdown ("Type country or code (e.g. LU)").

---

## Page-Specific Components

- `components/suppliers/SuppliersView.tsx`, `QuickSupplierModal.tsx`, `ErpLookupPanel.tsx`; `common/PaginationBar`, `common/SearchableSelect`.

## Accessibility (built)

- Search and filter have accessible names ("Search suppliers", "Filter supplier status").
- Badge text is visible (not colour only). See [dialogs.md](dialogs.md) for the register dialog's known focus-trap gap.

## Recommendations

- Wide tables: keep horizontal scroll inside the table container at 375 px rather than hiding columns.
