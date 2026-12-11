# CC-12 – Portfolio Overview dashboard: one page showing where everything stands

> **Status:** Approved (5 Dec 2026) – decisions D1–D7 confirmed by product owner 5 Dec (§3).
>
> **Follows:** `CLAUDE.md` workflow (`spec-driven-development` → `planning-and-task-breakdown` → `incremental-implementation` + `test-driven-development`; `api-and-interface-design`, `fastapi-best-practices`; **`security-and-hardening` for T1** – new aggregate read over contract data, must not leak confidential contracts through counts or totals; `frontend-ui-engineering`, `ui-ux-pro-max`, `accessibility-engineering` for T2).
> **Depends on:** CC-06 (`sql_awaiting_me_expr`, review cycles), CC-07 (contract page, Supplier 360, list filters incl. `parseContractFiltersFromSearch`), D5 (`visibility_predicate`, confidential).
> **Fixes a tracking gap:** CC-07 §2 routed "Dashboard / overview page" to CC-11, but CC-11 became the Assistant chatbot. No spec owned the dashboard. CC-12 owns it from now on (CC-07 itself is not edited; doc 10 is updated in T3).
> **Demo date:** 6 Dec 2026. **Demo scope = Phase 1 (T0–T3) only**, budget ~2 hours. Phase 2 (T4–T6) is after the demo. Cut order in §9.
> **First commit:** commit this approved spec file before starting T0.

---

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Done | `0ca62de` | Empty `app/dashboard/` router registered; `src/api/dashboard.ts` types; `WorkspaceView "overview"`. No behaviour. |
| T1 | Done | `426a153` | `GET /dashboard/summary`; `tests/test_dashboard_summary.py` 21 tests. AC-23.4/23.5 leakage tests written first (red on 404), then AC-23.3 parity (5 users × ALL/SCOPED), then the rest. |
| T2 | Done | `084534b` | Overview page, `KpiCard`, `NeedsActionTable`, `handleOpenWorkspace`, sidebar item; `Dashboard.test.tsx` 10 tests. |
| T3 | Done | `docs(CC-12 T3)` commit | ACs US-23 + matrix, openapi.yaml (additions only), 04, Postman, 07 + `pages/overview.md`, 08, 10, ADR-0019, 09, CHANGELOG, README. |
| T4 | Not started (Phase 2) | | |
| T5 | Not started (Phase 2) | | |
| T6 | Not started (Phase 2) | | |

**Amendments**
- 5 Dec 2026 (PO): Notice ≤ 90 days card is display-only (D4, §4.3, AC-23.12).
- 5 Dec 2026 (PO, asked during T1): a `SIGNED`/`ACTIVE` contract with a `value` but **no `currency`** is not summed and is counted in `live_without_value` (D3, AC-23.6).

**Deviations from this spec**
- Implementation choices the spec did not fix:
  - `/overview` was added to `VIEW_PATHS`/`PATH_TO_VIEW` so the sidebar item has a URL and Back/deep links work. It is still rendered by `WorkspacePage`, so there is no new top-level route, and no existing path parsing changed.
  - The six-column KPI grid starts at Tailwind `xl` (≥ 1280 px), so 1440 px shows 6 columns.
  - Needs action tie-break: within each reason, fewest days to notice first, then `contract_ref`.
  - "Open review cycles" and "Live value" open the Workspace with a status filter. That list can include expired contracts (the list's existing behaviour), so the list may show more than the card count, as §4.3 already implies.
- Empty state (AC-23.14): the API has no "visible contracts" count. The note shows when **every** figure is zero, so a user whose only visible contracts are, for example, far-off drafts would also see it. A Phase 2 additive field `visible_contracts` would make this exact. This is not fixed now because it would change the approved response shape.

**Verification** (5 Dec 2026)
- After each task: `ruff check app tests seed.py` ✅ · `pytest -v` ✅ 184 passed (163 before CC-12 + 21) · `npm run typecheck` ✅ · `npm run lint` ✅ · `npm test` ✅ 129 passed / 24 files · `npm run build` ✅.
- Leakage tests mutation-checked: removing `visibility_predicate` from the live-value and Needs action queries makes AC-23.4 (both modes) and AC-23.5 fail.
- `export_openapi.py`: diff is additions only (139 lines), so no existing endpoint or schema changed. No migration, no new dependency. `visibility_predicate` and the Workspace tiles are unchanged.
- Known flake (not CC-12): `WorkspacePage.test.tsx` "…RBAC in collapsible Sidebar (AC-6.4)" failed once under full-suite load on the T0 run. It passed in isolation and on rerun, and passed in all later runs.
- **Not yet done (human):** the manual demo check in §7 (Meera / Daniel / Admin figures, C7 counted only for Admin/assigned, every card click) and the visual check at 375 / 768 / 1024 / 1440 px in light and dark mode. Screenshot `18-overview.png` is listed in 07-Screen-Designs.

---

## 1. Why

- **Q74** – senior managers work "via dashboards and approvals"; today there is no page that shows the whole portfolio. The three Workspace tiles answer "what is in my queue", not "where does the portfolio stand".
- **Q32** – "fix missed renewal and notice deadlines first; a dashboard alone will not solve it." → The dashboard is a **front door to action**: every number opens the list or contract where the action happens. It does not replace the Workspace tiles, alerts or review cycles.
- **Q33 / Q43** – cycle-time and baseline reporting are wanted but baselines are estimates (doc 10). → Cycle-time charts are **out of scope**; Phase 1 shows only current-state counts that come straight from existing data.
- **Q73 / Q68 / ADR-S4** – users see only what they may see; confidential contracts stay invisible "including in counts and totals".
- Product owner, 5 Dec: wants one clean page that shows where everything stands.

## 2. Scope

### Phase 1 – demo (6 Dec)

| ID | Item | In |
|---|---|---|
| P1-1 | New sidebar item **Overview** (Lucide `Gauge`), placed first; page title "Portfolio overview", `As of <business date>` | ✅ |
| P1-2 | KPI row (6 cards): Live contract value (per currency) · Active contracts · Notice ≤ 90 days · At risk · Awaiting me · Open review cycles | ✅ |
| P1-3 | **Needs action** table: up to 8 visible contracts, ordered by urgency (§4.1), with ref, title, supplier, owner, notice deadline, days left, reason chip | ✅ |
| P1-4 | Every KPI and row is clickable and opens the existing Workspace list (with the bucket/filter applied) or the contract page | ✅ |
| P1-5 | One read-only endpoint `GET /api/v1/dashboard/summary`, all figures through `visibility_predicate` | ✅ |
| P1-6 | Loading, error (retry) and empty states; 375 / 768 / 1024 / 1440 px; keyboard; dark mode | ✅ |

### Phase 2 – after the demo (same spec, built after Phase 1 is verified)

| ID | Item | In |
|---|---|---|
| P2-1 | Notice deadline timeline: visible contracts per month for the next 6 months (CSS bars, no chart library) | ✅ later |
| P2-2 | Pipeline: count per contract status `DRAFT → IN_REVIEW → APPROVED → SIGNED → ACTIVE`, plus Expired/Terminated | ✅ later |
| P2-3 | Review bottlenecks: active `IN_REVIEW` steps per role (Legal / Finance / Security / other) and how many are past `due_date` | ✅ later |
| P2-4 | Supplier health: count per supplier status × risk, suppliers with expired compliance documents | ✅ later |

### Out of scope

- Cycle-time, trend or historical charts (no baselines – Q33/Q43); snapshots table.
- FX conversion or a single "total value" across currencies.
- Saved/custom dashboards, widgets the user arranges, export of the dashboard, scheduled e-mail of the dashboard.
- Making Overview the landing page (see D2).
- Any write action on the dashboard page.

## 3. Decisions – confirmed by product owner (5 Dec 2026)

| ID | Question | Decision | Why |
|---|---|---|---|
| **D1** | Who sees the Overview | **All signed-in users**; every figure is computed for *that user's* visible contracts (same `visibility_predicate` as the Workspace). A Business Owner sees their own portfolio; Procurement sees everything not confidential-and-unassigned; Admin sees all. | One page, no new permission rule; reuses ADR on D5 visibility. |
| **D2** | Landing page after sign-in | **Unchanged – Workspace stays the default.** Overview is the first sidebar item. | Changing the landing page the day before the demo touches tested flows (deep links, notifications). Revisit after the demo. |
| **D3** | Contract value | **"Live value" = sum of `value` for visible contracts with status `SIGNED` or `ACTIVE` that are not expired, shown per currency** (one line per currency, largest first). Contracts with no value are counted in a "+ n without value" note. | No FX rates exist; adding currencies would be wrong. Draft/in-review values are not commitments. |
| **D4** | "Notice ≤ 90 days" | **`DUE_SOON` + `AT_RISK` buckets, excluding expired** (i.e. notice deadline ≤ 90 days, including passed-but-not-expired). **Amended 5 Dec (PO): card is display-only, not clickable** – no Workspace filter matches this exact set, so a click would show a list that does not match the number. | Same bucket rules as the tiles (`sql_bucket_expr`) – the numbers must agree with the Workspace. |
| **D5** | Needs action ordering and limit | **Top 8**: first `AT_RISK` (notice passed first, then fewest days left), then `AWAITING_ME`, then `DUE_SOON`; a contract appears once with its most urgent reason. "View all" opens the Workspace. | Shows what to do today without becoming a second list screen. |
| **D6** | Audit | **No audit event for viewing the Overview** (read-only aggregate, same as `GET /workspace/summary`). Opening a contract from it is audited as today. | Consistent with existing read endpoints; audit stays for writes, denials, document views. |
| **D7** | Dependencies / data model | **No new dependency, no migration, no change to existing response shapes.** Bars in Phase 2 are plain CSS. | `CLAUDE.md` "ask the human before" list; lowest risk before the demo. |

## 4. API & UI contract

### 4.1 Endpoint (`backend/app/dashboard/`: `router.py`, `service.py`, `schemas.py`)

`GET /api/v1/dashboard/summary` – auth required; no query parameters in Phase 1.

```json
{
  "as_of": "2026-12-06",
  "kpis": {
    "live_value": [{"currency": "EUR", "amount": "1250000.00", "contracts": 4}],
    "live_without_value": 1,
    "active_contracts": 5,
    "notice_90_days": 3,
    "at_risk": 1,
    "awaiting_me": 2,
    "open_review_cycles": 2
  },
  "needs_action": [
    {
      "contract_id": "uuid",
      "contract_ref": "NS-2026-0003",
      "title": "…",
      "supplier_name": "…",
      "owner_name": "…",
      "status": "ACTIVE",
      "notice_deadline": "2026-12-20",
      "days_to_notice": 14,
      "reason": "AT_RISK"
    }
  ],
  "needs_action_total": 6
}
```

Rules:
- `active_contracts` = visible, status `ACTIVE`, not expired (`sql_is_expired`).
- `at_risk`, `awaiting_me` **must equal** `GET /workspace/summary` for the same user and day (reuse `sql_bucket_expr`, `sql_awaiting_me_expr`; ideally call `get_workspace_summary`).
- `notice_90_days` = count of `bucket IN (DUE_SOON, AT_RISK)`.
- `open_review_cycles` = visible contracts with a review cycle in `OPEN` or `IN_REVIEW`.
- `reason` ∈ `AT_RISK | AWAITING_ME | DUE_SOON`; `needs_action` max 8; `needs_action_total` = distinct visible contracts with any reason.
- Every query has `.where(visibility_predicate(user))`; no supplier- or document-level figures in Phase 1.
- Layering: router → `service.get_dashboard_summary(db, user, today)` → repository-level queries in `app/contracts/repository.py` (new functions, existing ones unchanged). Uses `business_today()`.
- Errors: only the standard 401. No new error codes.

### 4.2 Frontend

- `src/api/dashboard.ts` – `getDashboardSummary()` via `apiFetch`; types `DashboardSummary`, `NeedsActionItem`.
- `src/pages/DashboardPage.tsx` – TanStack Query key `["dashboard-summary", user.id]`; invalidated wherever `["workspace-summary"]` is invalidated today.
- `src/components/dashboard/KpiCard.tsx`, `NeedsActionTable.tsx`.
- Sidebar: `WorkspaceView` gains `"overview"`; rendered by `WorkspacePage` like the other views (no new top-level route). Page file `design-system/northstar/pages/overview.md` (tokens from MASTER.md only; no new colours).
- Layout: KPI cards in a grid (1 col @375, 2 @768, 3 @1024, 6 @1440); Needs action table below; on 375 px the table becomes stacked cards. Numbers `tabular-nums`. Reason chips reuse the tile colours (danger / accent / warning).

### 4.3 Click targets (P1-4)

| Element | Opens |
|---|---|
| Live value, Active contracts | Workspace, filter `status = [ACTIVE]` (and `SIGNED` for Live value) |
| Notice ≤ 90 days | **Not clickable** (amended 5 Dec, see D4) – rendered as a plain card, not a button |
| At risk | Workspace, bucket `AT_RISK` |
| Awaiting me | Workspace, bucket `AWAITING_ME` |
| Open review cycles | Workspace, filter `status = [IN_REVIEW]` |
| Needs action row | Contract page `/contracts/:id` |
| "View all" | Workspace, sort `notice_deadline asc` |

Implementation: `WorkspacePage` exposes one handler `openWorkspace({ bucket?, filters? })` that sets `activeBucket` / `filters` and switches to `"workspace"`. No change to the URL parsing that already exists.

## 5. Tasks

| ID | Task | Phase | Test first |
|---|---|---|---|
| **T0** | Commit approved spec. Scaffold `app/dashboard/` (empty router registered under `/api/v1`), `src/api/dashboard.ts` types, `WorkspaceView "overview"`. No behaviour. | 1 | – |
| **T1** | Backend `GET /dashboard/summary` (§4.1). **Leakage tests first** (`security-and-hardening`). | 1 | `tests/test_dashboard_summary.py` |
| **T2** | Frontend Overview page: KPI cards, Needs action table, states, click targets (§4.2–4.3), sidebar item. | 1 | `Dashboard.test.tsx` |
| **T3** | Docs per `CLAUDE.md` DoD: ACs `US-23` + coverage matrix, regenerated `openapi.yaml`, `04-API-Spec.md`, Postman request, `07-Screen-Designs.md` + `pages/overview.md`, `08-Solution-Design.md`, `10-Real-Simulated-Backlog.md` (move "Dashboards" row: current-state overview = Real; cycle-time = backlog), **ADR-0019** (D1–D7), `09-Test-Evidence.md`, CHANGELOG, README test counts. | 1 | – |
| T4 | Notice timeline (P2-1) + pipeline (P2-2): extend response with `notice_by_month[]`, `status_counts[]` (additive fields only). | 2 | extend both test files |
| T5 | Review bottlenecks (P2-3): `review_steps_by_role[]` with `in_review`, `overdue`. | 2 | extend |
| T6 | Supplier health (P2-4) via `list_suppliers` logic (visibility-safe contract counts, compliance flag); docs for Phase 2. | 2 | extend |

One commit per task: `feat(CC-12 Tn): …` / `docs(CC-12 T3): …`.

## 6. Acceptance criteria to add (`US-23`, `AC-23.x`) – Phase 1 minimum

- AC-23.1 [UI] Every signed-in role sees **Overview** as the first sidebar item; the page shows "Portfolio overview" and "As of <business date>".
- AC-23.2 [API] `GET /dashboard/summary` without a session → 401.
- AC-23.3 [API] `at_risk` and `awaiting_me` equal the values of `GET /workspace/summary` for the same user and day.
- AC-23.4 [API] A confidential contract the user is not assigned to is **not counted** in any KPI, **not included** in any `live_value` amount and **not listed** in `needs_action` (Procurement user not assigned to C7). Admin sees it counted.
- AC-23.5 [API] A Business Owner's figures include only contracts visible to them (`VISIBILITY_MODE=SCOPED`).
- AC-23.6 [API] `live_value` sums only `SIGNED`/`ACTIVE`, non-expired contracts, one entry per currency; contracts without value are counted in `live_without_value`, not summed.
- AC-23.7 [API] `active_contracts` excludes expired and terminated contracts.
- AC-23.8 [API] `notice_90_days` = number of visible contracts in bucket `DUE_SOON` or `AT_RISK`.
- AC-23.9 [API] `open_review_cycles` counts visible contracts with a cycle in `OPEN` or `IN_REVIEW`.
- AC-23.10 [API] `needs_action` has at most 8 items, each contract once with its most urgent reason, ordered `AT_RISK` (passed first, then fewest days) → `AWAITING_ME` → `DUE_SOON`; `needs_action_total` gives the full count.
- AC-23.11 [API] Calling the endpoint creates no audit event and changes no data.
- AC-23.12 [UI] Clicking At risk / Awaiting me opens the Workspace with that bucket active; clicking a Needs action row opens the contract page; the Notice ≤ 90 days card is not a button and has no click action.
- AC-23.13 [UI] Live value shows one line per currency; no combined total is shown.
- AC-23.14 [UI] With no visible contracts the page shows an empty state ("No contracts visible to you yet") and zeros, not an error.
- AC-23.15 [UI] On API error the page shows "Overview unavailable – Retry" and Retry refetches.
- AC-23.16 [UI] Works at 375 / 768 / 1024 / 1440 px, keyboard-only (cards and rows are buttons/links with visible focus), dark mode, 4.5:1 contrast.

## 7. Tests and definition of done

- Backend: `tests/test_dashboard_summary.py` – names `test_ac_23_<n>_…`; **AC-23.4 and AC-23.5 written first**. Tests create their own contracts (no reliance on seed counts); every write in setup sends `If-Match`.
- Frontend: `Dashboard.test.tsx` – `it("AC-23.<n> …")` for 23.1, 23.12–23.15.
- Commands: `ruff check app tests seed.py`, `pytest -v`, `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`; `export_openapi.py`.
- Manual demo check: as Meera (Procurement), Daniel (Business Owner) and Admin – figures differ as expected; C7 counted only for Admin/assigned users; every card click lands on the matching list.
- Docs: T3 list above.

## 8. Guardrails

- **Always:** every query through `visibility_predicate(user)`; reuse `sql_bucket_expr`, `sql_is_expired`, `sql_awaiting_me_expr` so numbers match the Workspace; additive response fields only in Phase 2.
- **Ask first:** any chart/UI library; any migration or snapshot table; making Overview the landing page; adding supplier/document figures to Phase 1; any FX conversion.
- **Never:** change `visibility_predicate`, existing endpoints or the Workspace tiles; put write actions on the Overview; show a cross-currency total; let a count include a contract the list would hide.

## 9. If time runs out before the demo (cut in this order)

1. Needs action stacked-card layout at 375 px (table scrolls horizontally instead).
2. "Live value" card (keep the other five).
3. Needs action table (KPI row alone, still clickable).
4. Whole CC-12 → demo the Workspace tiles + Supplier 360, and say the Overview is specified (CC-12) and next.

**Never cut (if CC-12 ships at all):** visibility through `visibility_predicate`, AC-23.4/23.5 leakage tests, numbers equal to the Workspace tiles.
