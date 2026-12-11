# ADR-0019: Portfolio overview – current-state figures for the user's visible contracts only

## Status
Accepted (2026-12-05)

## Context
Senior managers work "via dashboards and approvals" (Q74), but the Workspace tiles only show "what is in my queue".
The business also said a dashboard alone will not fix missed notice deadlines (Q32), so the page must lead to action.
Baselines for cycle-time reporting are estimates (Q33, Q43), and confidential contracts must stay invisible "including
in counts and totals" (Q73, Q68, ADR-0001). The demo is on 6 Dec 2026, so the change must not touch tested flows.

## Decision
One read-only page, **Overview** (`/overview`, first sidebar item), backed by `GET /api/v1/dashboard/summary`
(CC-12 decisions D1–D7, confirmed by the product owner on 5 Dec 2026):

1. **D1 – audience and visibility:** every signed-in role sees the page; every figure is computed with
   `visibility_predicate(user)` – the same predicate as the Workspace. No new permission rule.
2. **D2 – landing page unchanged:** the Workspace stays the default after sign-in.
3. **D3 – Live value:** sum of `value` of `SIGNED`/`ACTIVE`, non-expired contracts, **one entry per currency**, largest
   first; no FX conversion and no combined total. Contracts with no value are counted in `live_without_value`.
   *PO, 5 Dec 2026:* a contract with a value but **no currency** is also counted in `live_without_value`.
4. **D4 – Notice ≤ 90 days:** buckets `DUE_SOON` + `AT_RISK` (expired excluded), same `sql_bucket_expr` as the tiles.
   *Amended by the PO, 5 Dec 2026:* the card is **display-only** – no Workspace filter matches this exact set.
5. **D5 – Needs action:** top 8 visible contracts, each once with its most urgent reason: `AT_RISK` (fewest days to
   notice first, so passed notices lead) → `AWAITING_ME` → `DUE_SOON`; `needs_action_total` gives the full count.
6. **D6 – audit:** viewing the overview records no audit event (read-only aggregate, like `/workspace/summary`).
7. **D7 – no new dependency, no migration, no change to existing response shapes.** `at_risk` and `awaiting_me` come
   from `get_workspace_summary`, so they always equal the tiles.

## Consequences
- Managers get one page that answers "where does the portfolio stand" and every clickable number opens the list or
  contract where the work happens.
- Numbers cannot drift from the Workspace: they share `sql_bucket_expr`, `sql_is_expired`, `sql_awaiting_me_expr` and
  `visibility_predicate`. Leakage is tested first (AC-23.4, AC-23.5) in `backend/tests/test_dashboard_summary.py`.
- Some card targets show a superset in the list (e.g. Active contracts → `status = ACTIVE` list also shows expired
  `ACTIVE` contracts at the end). Accepted for Phase 1; Notice ≤ 90 days is not clickable for that reason.
- The page cannot tell "no visible contracts" from "visible contracts but every figure is zero"; the empty-state note
  shows when every figure is zero. An additive `visible_contracts` field could fix this later.
- Cycle-time and trend charts stay in the backlog (need snapshots). Phase 2 (timeline, pipeline, review bottlenecks,
  supplier health) adds fields only.
- ACs: AC-23.1–AC-23.16 in [03-Acceptance-Criteria.md](../03-Acceptance-Criteria.md).

## Source
[CC-12 spec](../specs/CC-12-portfolio-dashboard.md) §3 (D1–D7, product owner, 5 Dec 2026); Q32, Q33, Q43, Q68, Q73,
Q74; ADR-0001.
