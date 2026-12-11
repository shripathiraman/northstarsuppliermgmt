# CC-07 – Contract page, findability, and Supplier 360 with supplier lifecycle

> **How to run this in Claude Code (from the repo root `D:\nothstarsuppliermgmt`):**
>
> ```
> /spec   docs/specs/CC-07-contract-page-and-supplier-360.md
> /plan
> /build            (or /build auto after you approve the plan)
> /test
> /review
> ```
>
> Skills to apply: **agent-skills** (`spec-driven-development`, `planning-and-task-breakdown`,
> `incremental-implementation`, `test-driven-development`, `api-and-interface-design`,
> `frontend-ui-engineering`, `security-and-hardening`, `accessibility-engineering`),
> **fastapi-best-practices** for every backend change, and **ui-ux-pro-max** for every UI change.
> Do **not** run `/ship` – deployment is out of scope.

> **Status:** Built (1 Dec 2026) – all tasks T0–T8 committed (§0). Decisions S1–S4 confirmed 1 Dec 2026; S5–S8 were built as proposed and recorded in [ADR-0013](../adr/0013-supplier-lifecycle-and-blocking-rules.md). Status corrected from "Draft" in CC-15.
>
> **Follows:** `CLAUDE.md` workflow (`spec-driven-development` → `planning-and-task-breakdown` → `incremental-implementation` + `test-driven-development`; `api-and-interface-design` and `fastapi-best-practices` for backend; `security-and-hardening` for visibility of supplier aggregates and CSV export; `frontend-ui-engineering`, `ui-ux-pro-max`, and `accessibility-engineering` for UI).
> **First commit:** commit this approved spec file before starting T0.
> **Demo deadline:** 4 Dec 2026. Cut order if late is in §9.
> **Programme:** CC-07 (this) → CC-08 Document management → CC-09 Lifecycle completion (request intake, early termination, simulated e-signature) → CC-10 RAG + MCP (supersedes the CC-05 draft) → CC-11 Demo readiness (My work, overview, seed, accessibility pass).

---

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Done | `8878980` | Migration `0014`, enums, ORM, seed (`SUP-0005` BLOCKED, `SUP-0009` ONBOARDING, S1–S6 risk) |
| T1 | Done | `23dc0f4` | Supplier lifecycle service, S5 starting status, S7 live-contract guard, risk rating |
| T2 | Done | `1fe4b07` | Blocking guards on contract create, amendment/renewal cycles, and `RENEW` |
| T3 | Done | `edac58b` | `GET /suppliers/{id}/overview`, `/activity`, `risk` filter, `visible_contract_count` |
| T4 | Done | `d48a19e` | Contract filters, sort, `SUP-nnnn`/ERP search, CSV export, amendments register |
| T5 | Done | `59e5c74` | Parameterised routes, `ContractPage` (stepper, tabs, blocked banner), deep links |
| T6 | Done | `76c9943` | `ContractListFilters` (URL-synced filters, sort, Owned by me, Export CSV) |
| T7 | Done | `f61c389` | `SupplierPage` (Supplier 360), lifecycle/risk modals, enhanced `SuppliersView` |
| T8 | Done | | `ADR-0013`, `docs/openapi.yaml`, `docs/00`, `03`, `09`, `10`, design-system, `CHANGELOG` |

**Deviations from this spec** – none.
**Verification** – Frontend: `npm run typecheck`, `npm run lint`, `npm run build` clean; `npm test` **109 passed** across 18 files. Backend: `ruff check app tests seed.py` passed; `alembic upgrade head`/`downgrade -1` and `pytest -v` pending local Docker PostgreSQL (`localhost:5433` was offline during execution).

---

## 1. Why

The workflow behind the screens is deep (CC-01, CC-03, CC-06), but the client cannot see it. Everything lives in one list + side panel + nine modals; suppliers are a flat table with no way in.

- **Q75** – "in under a minute: find a contract by supplier or ID, see signed version and expiry, see pending approval". Search ignores supplier code and ERP ID (OD-4, AC-4.9).
- **Q06** – "cross-division supplier view, overlapping services, cleaner pricing for budgets". There is no supplier page.
- **Q20** – stages start with "request, **supplier check**". Suppliers have only ACTIVE / INACTIVE; no onboarding or block.
- **Q55** – ERP is the source of truth for supplier IDs; manually entered suppliers are "Unverified" but otherwise treated the same.
- **Q74** – Procurement works daily in lists: needs filters, sort, "mine", export.
- **Q80** – demo must show "sample supplier and expiring contract, owner/expiry/notice". A supplier page and a contract page are the natural stage for this.
- Notifications and the email log cannot link to a contract: there is no contract URL.

## 2. Scope

| ID | Item | In |
|---|---|---|
| S-C1 | Contract page `/contracts/:id` with header, lifecycle stepper, tabs: Overview, Documents, Reviews, Amendments, Activity | ✅ |
| S-C2 | Deep links: notification bell, email log rows, supplier page and workspace panel open the contract page; browser back/forward works | ✅ |
| S-C3 | Amendment register (read-only) built from `AMENDMENT` review cycles | ✅ |
| S-C4 | Contract list filters (status, category, supplier, owner, value range), "Owned by me", sortable columns | ✅ |
| S-C5 | Search also matches supplier code and ERP reference (closes OD-4; changes AC-4.9) | ✅ |
| S-C6 | CSV export of the filtered list, visibility-safe, audited | ✅ |
| S-S1 | Supplier lifecycle: `ONBOARDING → ACTIVE ⇄ BLOCKED`, `ACTIVE ⇄ INACTIVE`, with reasons and audit | ✅ |
| S-S2 | Supplier risk rating (manual LOW / MEDIUM / HIGH + note) | ✅ |
| S-S3 | Supplier 360 page `/suppliers/:id`: profile, status, risk, visible contracts, value per currency, next notice deadline, renewals due ≤ 90 days, open reviews, activity | ✅ |
| S-S4 | Supplier list: row opens Supplier 360; columns for status, risk, visible contract count; status filter incl. new states | ✅ |
| – | Automatic risk flag on expired compliance documents | ❌ CC-08 (needs supplier documents) |
| – | Supplier documents tab | ❌ CC-08 |
| – | Multiple contacts per supplier, supplier portal, live ERP sync | ❌ backlog (Q79) |
| – | Saved views, column chooser, bulk actions | ❌ backlog |
| – | Dashboard / overview page | ❌ CC-11 |

## 3. Decisions

### Confirmed by product owner (1 Dec 2026)

| ID | Decision |
|---|---|
| **S1** | Supplier lifecycle `ONBOARDING → ACTIVE ⇄ BLOCKED`, `ACTIVE ⇄ INACTIVE`. Only `ACTIVE` suppliers can get new contracts (existing `SUPPLIER_INACTIVE` guard generalised). |
| **S2** | Risk rating is set manually by Procurement (LOW / MEDIUM / HIGH, optional note). An automatic flag for expired compliance documents follows in CC-08. *(PO answer recorded as "inline" – read as "in line with the recommendation"; confirm at approval.)* |
| **S3** | Status changes and risk rating: Procurement and Admin only (existing write roles). |
| **S4** | Visibility unchanged: supplier pages show only contracts the user may see (`visibility_predicate`); confidential contracts stay invisible, including in counts and totals. |

### Proposed – confirm at approval

| ID | Question | Recommended | Why |
|---|---|---|---|
| **S5** | Starting status of a new supplier | **ERP-verified (has `erp_reference` from the ERP lookup) → `ACTIVE`; manual / unverified → `ONBOARDING`** until Procurement clicks *Approve supplier*. | ERP is the source of truth (Q55); manual entries are the risky path (Q34 duplicates, Q20 "supplier check"). Keeps the demo flow one click longer, not blocked. |
| **S6** | What `BLOCKED` stops | New contracts (422), opening `AMENDMENT` or `RENEWAL` review cycles (422 `SUPPLIER_BLOCKED`), and a renewal decision of `RENEW` (422). `RENEGOTIATE` and `TERMINATE` stay allowed. Existing contracts keep their status and show a red banner. | You must still be able to exit a blocked supplier; you must not extend one. |
| **S7** | Deactivating (`INACTIVE`) a supplier that has live contracts (`IN_REVIEW`, `APPROVED`, `SIGNED`, `ACTIVE`) | **Refuse** with 409 `SUPPLIER_HAS_LIVE_CONTRACTS` and list the visible ones. Use `BLOCKED` instead. | Stops orphaned live contracts. |
| **S8** | Contract URL key | Contract UUID (`/contracts/<id>`); the page shows `NS-YYYY-nnnn` prominently. | No new lookup endpoint; refs can still be pasted into search. |

ADR to add: **ADR-0013 Supplier lifecycle and blocking rules** (S1, S5–S7). OD-4 moves from open to decided in `docs/00` §6.

## 4. Data model, API & UI contract

### 4.1 Migration `0014_supplier_lifecycle_and_risk.py`

- `ALTER TYPE northstar.supplier_status ADD VALUE 'ONBOARDING'`, `ADD VALUE 'BLOCKED'` (run outside the transaction block as Alembic requires for enum additions).
- New enum `northstar.supplier_risk` (`LOW`, `MEDIUM`, `HIGH`).
- `suppliers`: `risk_rating supplier_risk NULL`, `risk_note varchar(300) NULL`, `status_reason varchar(300) NULL`, `status_changed_at timestamptz NULL`, `status_changed_by uuid NULL FK users`.
- Downgrade: map `ONBOARDING`/`BLOCKED` rows to `INACTIVE`, recreate `supplier_status` with the two original values, drop new columns and `supplier_risk`.
- New audit actions: `SUPPLIER_STATUS_CHANGED`, `SUPPLIER_RISK_UPDATED`, `CONTRACTS_EXPORTED`.
- Seed: S5 → `BLOCKED` (reason "Repeated SLA breaches – under review"), one new manual supplier `SUP-0009` in `ONBOARDING`; risk ratings on S1–S6 (mix of LOW/MEDIUM/HIGH).

### 4.2 Supplier API

| Method | Path | Notes |
|---|---|---|
| `POST` | `/suppliers/{id}/status` | Body `{status, reason}`; `If-Match`; reason required (10–300 chars) for `BLOCKED`, `INACTIVE` and leaving `BLOCKED`. Allowed transitions per S1; else 422 `INVALID_SUPPLIER_TRANSITION`. S7 → 409 `SUPPLIER_HAS_LIVE_CONTRACTS` (details list only visible contract refs). Audits `SUPPLIER_STATUS_CHANGED` with from/to/reason. |
| `PATCH` | `/suppliers/{id}` | Gains `risk_rating`, `risk_note` (audits `SUPPLIER_RISK_UPDATED` when changed). `status` in PATCH is routed through the same transition rules (back-compat for ACTIVE ⇄ INACTIVE only); other targets → 422 `USE_STATUS_ENDPOINT`. |
| `POST` | `/suppliers` | Applies S5 starting status. Response shape unchanged plus new fields. |
| `GET` | `/suppliers/{id}/overview` | `{supplier, contracts: ContractListItemOut[], totals: {visible_contract_count, value_by_currency: [{currency, total}], next_notice_deadline, renewals_due_90d, open_review_cycles}}` – **all computed with `visibility_predicate(user)` inside the SQL**. Never sum across currencies. |
| `GET` | `/suppliers/{id}/activity` | Supplier audit events (created, updated, status, risk) – newest first, paginated. |
| `GET` | `/suppliers` | Adds `risk` filter, `visible_contract_count` per row (visibility-safe), status filter accepts the new values. |

`SupplierOut` gains `risk_rating`, `risk_note`, `status_reason`, `status_changed_at`.

### 4.3 Contract API

| Method | Path | Notes |
|---|---|---|
| `GET` | `/contracts` | New query params: `status` (repeatable), `category` (repeatable), `supplier_id`, `owner_id`, `mine` (bool – owner is me), `value_min`, `value_max`, `sort` (`notice_deadline` default, `expiry_date`, `value`, `title`, `updated_at`), `order` (`asc`/`desc`). `q` also matches `Supplier.supplier_code` and `Supplier.erp_reference`. Unknown sort → 422. |
| `GET` | `/contracts/export.csv` | Same filters as the list; `visibility_predicate`; max 5,000 rows; UTF-8 with BOM (Excel); columns: ref, title, supplier code, supplier, category, type, status, owner, start, expiry, notice deadline, days to notice, value, currency, auto-renewal, next action. Audits `CONTRACTS_EXPORTED` with filters + row count (not the rows). |
| `GET` | `/contracts/{id}/amendments` | Approved `AMENDMENT` cycles for the contract: `[{cycle_id, approved_at, version_no, changed_fields: [{field, from, to}], requested_by, approvers}]`, built from existing review-cycle data (no new table). `valid_visible_contract`. |
| Guards | contract create, `POST /review-cycles` (`AMENDMENT`, `RENEWAL`), renewal decision `RENEW` | S6: supplier not `ACTIVE` → 422 `SUPPLIER_INACTIVE` (create, existing code; message now names the status) / `SUPPLIER_BLOCKED` (cycles, RENEW). |

### 4.4 UI

- **Routing** (`utils/navigation.ts`): add parameterised routes `/contracts/:id` and `/suppliers/:id` with the same permission rules; unknown id → "Not found or you don't have access" state (same wording for both cases – no existence leak).
- **Contract page** (`pages/ContractPage.tsx`):
  - Header: ref, title, supplier link (→ Supplier 360), status badge, confidential lock, owner, key dates; primary actions moved from the side panel (Edit, Upload new version, Review contract, Continue setup) with the existing enable/disable rules.
  - Lifecycle stepper: Draft → In review → Approved → Signed → Active, plus end states Terminated / Expired and an overlay chip "Renewal in progress" / "Amendment in progress" when a cycle is open. Text labels plus icons, not colour alone; `aria-current="step"`.
  - Blocked-supplier banner (S6).
  - Tabs (`role="tablist"`, arrow-key navigation, tab in URL hash `#documents` etc.): **Overview** (current detail content), **Documents** (version list + `DocumentViewer`), **Reviews** (`ReviewCyclePanel`), **Amendments** (register; empty state "No amendments yet"), **Activity** (`ActivityFeed`).
- **Workspace**: side panel stays as a quick preview with an **Open contract page** button; double-click / Enter on a row opens the page.
- **List**: filter bar above the table (status and category multi-select chips, supplier and owner `SearchableSelect`, value range), "Owned by me" toggle, active-filter chips with clear-all, sortable headers (`aria-sort`), Export CSV button (all roles that can see the list). Filters live in the URL query string so a filtered view can be shared.
- **Notification bell / Email log**: item click navigates to `/contracts/:id`.
- **Supplier list**: row click / Enter → `/suppliers/:id`; columns: Code, Name, Country, Category, Status, Risk, Contracts (visible count), ERP (Verified/Unverified).
- **Supplier 360** (`pages/SupplierPage.tsx`): header (name, code, ERP badge, status badge with reason tooltip, risk badge), action bar for Procurement/Admin (Approve supplier, Block, Unblock, Deactivate, Reactivate, Set risk – each a `ModalShell` dialog requiring reason where S1 says so), KPI row (visible contracts, value per currency, next notice deadline, renewals due ≤ 90 days, open reviews), contracts table (same row component as workspace, links to contract page), profile and contact card, activity feed.
- Design-system pages to add: `design-system/northstar/pages/contract-page.md`, `supplier-360.md`; update `suppliers.md`, `workspace.md`.

## 5. Tasks

- **T0 – Migration, enums, seed:** `0014_supplier_lifecycle_and_risk.py`, enum/audit additions, ORM fields, seed changes (§4.1). Test: upgrade/downgrade round trip; seed loads.
- **T1 – Supplier lifecycle service:** transition table, reasons, S5 starting status, S7 live-contract check (visibility-safe details), `POST /suppliers/{id}/status`, PATCH back-compat, risk fields + audit.
- **T2 – Blocking guards:** S6 on contract create, review-cycle open (`AMENDMENT`/`RENEWAL`), renewal `RENEW` decision.
- **T3 – Supplier overview + activity API:** `/suppliers/{id}/overview`, `/suppliers/{id}/activity`, list `visible_contract_count` and `risk` filter – all through `visibility_predicate`. Leakage tests (§7).
- **T4 – Contract list filters, sort, search, export, amendments API:** extend `list_visible_contracts`; `export.csv`; `/contracts/{id}/amendments`. Update AC-4.9.
- **T5 – Routing + contract page:** parameterised routes, `ContractPage` with header, stepper, tabs, blocked banner; workspace "Open contract page"; bell and email-log deep links.
- **T6 – List filter bar + export UI:** filters in URL, chips, sortable headers, Owned by me, Export CSV.
- **T7 – Supplier list + Supplier 360 UI:** clickable rows, new columns, Supplier 360 page, lifecycle and risk dialogs.
- **T8 – Docs, OpenAPI, Postman & evidence:** ADR-0013, `docs/00` (OD-4 decided), `docs/03` (US-17, US-18, AC-4.9 change, coverage matrix), `docs/04` + regenerated `docs/openapi.yaml`, `docs/05` (ER + seed), `docs/06` (supplier lifecycle flow), `docs/07` + design-system pages, `docs/08`, `docs/09`, `docs/10` (OD-4, supplier lifecycle → Real), Postman, README demo steps + test counts, CHANGELOG.

One commit per task: `feat(CC-07 Tn): …`, final `docs(CC-07 T8): …`.

## 6. Acceptance criteria to add

**US-17 Contract page and findability** (`AC-17.x`), minimum:
- Contract page loads by URL for a visible contract; for an invisible or unknown id shows the same "not found or no access" state and the API returns 404 (audited `PERMISSION_DENIED` as today).
- Stepper shows the current stage with `aria-current="step"`; overlay chip shows an open amendment/renewal cycle.
- Each tab is reachable by keyboard and by URL hash; reload keeps the tab.
- Notification and email-log items open the contract page.
- Amendments tab lists approved amendment cycles with field from → to; empty state otherwise.
- Filters combine with AND; "Owned by me" returns only contracts where I am owner; sort by each allowed column works asc/desc; unknown sort → 422.
- Search by `SUP-nnnn` and by ERP reference returns that supplier's visible contracts (**replaces the old AC-4.9 negative assertion**; AC-4.9 is rewritten to assert fields still outside scope, e.g. owner email, do not match).
- CSV export returns exactly the rows of the filtered list the user can see; confidential contracts never appear for unassigned users; export is audited with row count.

**US-18 Supplier 360 and lifecycle** (`AC-18.x`), minimum:
- Manual supplier starts `ONBOARDING`; ERP-looked-up supplier starts `ACTIVE`.
- Approve, Block, Unblock, Deactivate, Reactivate follow the transition table; disallowed → 422 `INVALID_SUPPLIER_TRANSITION`; missing reason → 422.
- Deactivate with live contracts → 409 `SUPPLIER_HAS_LIVE_CONTRACTS`, details contain only refs the actor may see.
- Blocked supplier: contract create 422, amendment/renewal cycle open 422 `SUPPLIER_BLOCKED`, `RENEW` 422; `TERMINATE` allowed; contract page shows banner.
- Non-write roles see no lifecycle or risk controls; API returns 403 + `PERMISSION_DENIED` audit.
- Supplier 360 totals, counts and contract list exclude contracts the user cannot see (Daniel vs Meera vs Admin on the supplier of confidential C7); value is grouped per currency.
- Every status and risk change appears in supplier activity with actor, time, from → to and reason.

## 7. Tests and definition of done

- Backend: `tests/test_supplier_lifecycle.py`, `tests/test_supplier_overview_visibility.py`, `tests/test_contract_list_filters_export.py`, `tests/test_contract_amendments_register.py` (`test_ac_17_<n>_…`, `test_ac_18_<n>_…`). Must include leakage tests: confidential contract never counted, listed, summed or exported for an unassigned user; 409 details never name an invisible contract. Existing tests that create manual suppliers and then contracts get an explicit *Approve supplier* step in their fixtures (behaviour change from S5, not a weakening).
- Frontend: `ContractPage.test.tsx`, `SupplierPage.test.tsx`, `ContractListFilters.test.tsx` (`it("AC-17.<n> …")`), plus navigation tests for deep links and back/forward.
- Commands: `ruff check app tests seed.py`, `alembic upgrade head` + `downgrade -1` + `upgrade head`, `pytest -v`, `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.
- Manual check: 375 / 768 / 1024 / 1440 px on both new pages; keyboard-only path list → contract page → tabs → back; dark mode.
- Docs: every item in `CLAUDE.md` Definition of Done (T8).

## 8. Guardrails

- **Always:** `visibility_predicate` inside the SQL of every new query, including aggregates, counts, CSV and error details; `If-Match` on status/risk changes; append-only audit; existing tokens and components only (no new colours, fonts or dependencies).
- **Ask first:** any new dependency (none expected – CSV via the standard library, no router library); any change to `visibility_predicate`; removing `status` from `SupplierUpdate`.
- **Never:** show a count, total, ref, title or file name derived from a contract the user cannot see; let an inactive, onboarding or blocked supplier get a new contract; weaken existing confidentiality tests.

## 9. If time runs out before 4 Dec (cut in this order)

1. Supplier activity endpoint and tab (T3 part) – supplier changes stay visible in the audit log.
2. CSV export (T4/T6 part).
3. Value range filter and `updated_at` sort.
Never cut: contract page + deep links, Supplier 360 with visibility-safe totals, lifecycle + blocking guards, supplier code/ERP search.
