# Supplier 360 Page (`/suppliers/:id`)

Overrides `design-system/northstar/MASTER.md` where specified.

## Layout & Structure
- **Max width:** `max-w-6xl`, centered, `gap-5`.
- **Header card:** Supplier code, status badge (with `status_reason` tooltip), ERP Verified / Unverified badge, Risk badge (`LOW` / `MEDIUM` / `HIGH`), supplier name, and Procurement/Admin-only lifecycle & risk action buttons (`Approve supplier`, `Block`, `Unblock`, `Deactivate`, `Reactivate`, `Set risk`).
- **KPI row:** 5-column responsive grid (`Visible contracts`, `Total value` grouped per currency, `Next notice deadline`, `Renewals due ≤ 90d`, `Open reviews`).
- **Main grid (`lg:grid-cols-3`):**
  - Left 2 columns: Visible contracts table (row click / Enter opens `/contracts/:id`).
  - Right column: Profile & Contact card + `ActivityFeed`.
- **Modals:** All lifecycle & risk actions use `ModalShell` with focus trap, Escape close, and `If-Match` / `Idempotency-Key` concurrency.


## CC-08 Documents Tab & Compliance Update
- Header displays `"Compliance expired"` badge (`AlertTriangle` + text) when `overview.compliance_expired` is true.
- Adds **Documents** tab (`#documents`) rendering `ManagedDocumentsTable` (`SUPPLIER` owner) with expiry column, `ComplianceStatusChip`, and `Add document` for Procurement/Admin.
