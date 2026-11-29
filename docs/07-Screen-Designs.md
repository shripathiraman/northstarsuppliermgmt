# Screen Designs – Northstar Contract Workspace MVP1

These are mockups for business owner approval. They use the seed data (today = 28 Nov 2026, signed in as Meera Iyer, Procurement). The source is [`archive/mockups-2026-11-28/screens.html`](archive/mockups-2026-11-28/screens.html); open it in a browser to see it at full size.

| Screen | Purpose | Stories | Key ACs |
|---|---|---|---|
| S1 Sign in | Seeded-user login, error message | US-1 | AC-1.1, AC-1.4 |
| S2 Workspace – default | Tiles, list sorted by notice deadline, detail, approvals, activity | US-2, US-3, US-5 | AC-2.1, AC-3.1, AC-5.1 |
| S3 Workspace – filter + search | At risk tile active combined with search "orbit" | US-2, US-4 | AC-2.3, AC-4.1, AC-5.3 |
| S4 View source | Read-only viewer, version history, superseded banner | US-6 | AC-6.1–6.3 |
| S5 States board | Empty, no match, not found, draft-only, no document, errors | all | see labels |

## S1 · Sign in
![S1](archive/mockups-2026-11-28/S1.png)

## S2 · Contract Workspace – default
![S2](archive/mockups-2026-11-28/S2.png)

**Layout:**

- **Top:** three status tiles; each one is a filter.
- **Left:** the contract list, with bucket badges and days remaining.
- **Centre:** owner, status, notice deadline, expiry, the next action, **View source**, and a greyed-out **Review contract** button (MVP2).
- **Right:** approvals and activity.

## S3 · Workspace – At risk filter + search
![S3](archive/mockups-2026-11-28/S3.png)

## S4 · View source
![S4](archive/mockups-2026-11-28/S4.png)

## S5 · States board
![S5](archive/mockups-2026-11-28/S5.png)

## UI decisions (business owner, 28 Nov 2026)

1. The tiles use the notice deadline, not the expiry date (BR-3/BR-4).
2. Due soon (31–90 days) and At risk (≤ 30 days or passed) are separate. Awaiting me can overlap with either. **Decided.**
3. The Review contract button is shown greyed out with "Coming in MVP2". **Decided.**
4. `VISIBILITY_MODE=SCOPED` is enabled by default, with confidential contracts restricted to `ADMIN`, owner, creator, and assigned approvers (BR-7).
5. PDFs preview inline via iframe and DOCX documents preview inline via client-side conversion (`mammoth` + sanitization in `docxPreview.ts`), both with a **Download** button in the viewer bar.

## Additional MVP1 Navigation Views Implemented

Beyond the core workspace screens (`S1`–`S5`), the collapsible left `Sidebar` provides:

- **Contract Creation** (`PROCUREMENT` and `ADMIN`): 3-step wizard (`Contract Details` → `Initial Document` → `Assign Approvers` excluding contract owner per BR-11) with inline Quick Supplier creation.
- **Suppliers** (all users view; `PROCUREMENT` and `ADMIN` can create, edit, and activate/deactivate via `SuppliersView` and `QuickSupplierModal`, using a searchable 249-country ISO 3166-1 alpha-2 dropdown filterable by country name or code that sends the uppercase alpha-2 code to the API).
- **Users** (`ADMIN` only): search by name/email/department, filter by role and active status, create/edit users, reset passwords, and toggle active status (`UsersView` and `UserModal`), with self-deactivation and self-role-demotion protection.
- **Field validation (application-wide standard)**: Every mandatory field across Login (`S1`), Supplier (`QuickSupplierModal`), User (`UserModal`), and Contract Creation (`CreateContractWizard`, including searchable `SearchableSelect` dropdowns) uses shared `validateRequiredField` / `getFieldInputClass` / `FieldError` helpers (`utils/validation.ts`, `components/common/FieldError.tsx`) so that entering and leaving a mandatory field blank immediately displays an inline field-level error (`aria-invalid` + `role="alert"`), and any newly added mandatory fields must follow this same pattern.
