# ADR-0012: Unified ReviewCycle model replacing separate contract approvals and renewal cases

## Status
Accepted (2026-11-29) — supersedes ADR-0011 and the pre-signing `contract_approvals` table.

## Context
Previously Northstar maintained two disconnected review models:
1. `contract_approvals` (`backend/app/contracts/approver_service.py`) for pre-signing reviews.
2. `renewal_cases` + `renewal_reviews` (`backend/app/renewals/service.py`) introduced by ADR-0011 to avoid colliding with ADR-0002 post-approval locks.

Neither model enforced an explicit `Submit for review` readiness gate, sequential step progression, role-based requirement evaluation (`LEGAL` always; `FINANCE` above a configurable value threshold; `SECURITY` for IT/Software/Cloud categories), default notice-buffer due dates, selective re-review after `RETURN`, explicit `REJECT`, or an audit-logged delegation path. Approvers also saw `Awaiting me` on unsubmitted `DRAFT` contracts, and Admin was not explicitly barred from approving on another reviewer's behalf.

## Decision
1. **One unified `ReviewCycle` model across three purposes (`INITIAL_APPROVAL`, `AMENDMENT`, `RENEWAL`).**
   - Tables: `review_cycles` (with a partial unique index `uq_review_cycles_one_active_per_contract` allowing at most one `OPEN` / `IN_REVIEW` / `RETURNED` cycle per contract), `review_steps` (sequential `sequence = 1, 2, ...`, `due_date`, `checklist` JSONB, `decision_category`, `decision_reason`, `owner_response`, `delegated_from_user_id`), and `review_round_events` (immutable round-by-round trail).
   - Removed legacy tables `contract_approvals`, `renewal_cases`, `renewal_reviews` and retired `/contracts/{id}/approvers*`, `/contracts/{id}/submit`, and `/renewals/*` endpoints in favour of `/review-cycles*` and `/contracts/{id}/review-cycles/current` (Alembic migration `0013_unified_review_cycles`).
   - Added `uplift` (`String(100)`) and `auto_renewal` (`Boolean`) to `contracts`, plus optional `proposed_*` columns on `review_cycles` for `AMENDMENT` and `RENEWAL` cycles (auto-applied on `AMENDMENT` approval; preserving ADR-0002 post-approval protection on `PATCH /contracts/{id}`).

2. **Explicit entry gate (`Submit for review`) & required-role evaluator.**
   - Contracts always start in `DRAFT` (`POST /contracts` rejects non-`DRAFT` creation).
   - Owners, Procurement, or Admin open a cycle (`OPEN`) and assign steps (`PUT /review-cycles/{id}/steps`), then click **Submit for review** (`POST /review-cycles/{id}/submit`), which is disabled until: a document version is attached; required roles are assigned (`LEGAL` always, `FINANCE` when effective value `> FINANCE_REVIEW_THRESHOLD` [default `100000`], `SECURITY` for `IT_SERVICES`, `SOFTWARE`, `CLOUD_HOSTING`); and due dates are in the future (`> today`) and before `notice_deadline` (when `notice_deadline > today`). Default suggested due date is `notice_deadline - REVIEW_DUE_BUFFER_DAYS` (`14`).
   - Only the currently active `IN_REVIEW` step inside an `IN_REVIEW` cycle triggers `Awaiting me`.

3. **Sequential decisions, Admin prohibition, and audited delegation.**
   - Decisions are `APPROVE`, `RETURN` (requires `decision_category` + `decision_reason`), and `REJECT` (terminal, requires `decision_category` + `decision_reason`; `INITIAL_APPROVAL` returns contract to `DRAFT`).
   - Approval never comes from AI or from Admin (`403 ADMIN_CANNOT_APPROVE`, audited `PERMISSION_DENIED`). Reassignment happens exclusively via `POST /review-cycles/{id}/steps/{step_id}/delegate` (same role, not owner, not already on cycle, audited `REVIEW_STEP_DELEGATED`).

4. **Return loop & selective re-review.**
   - Returned cycles (`RETURNED`) resubmit only with a new `ContractVersion` OR a written `owner_response` per returned step (`POST /review-cycles/{id}/resubmit`), incrementing `current_round`.
   - New version resets `LEGAL` (+ `SECURITY` for IT/Software/Cloud) + `RETURNED` steps; changed commercial terms reset `FINANCE`; changed dates/notice/auto-renewal reset `LEGAL` + `FINANCE`; unaffected `APPROVED` steps remain `APPROVED`.

5. **Completion paths & deadlines.**
   - All steps `APPROVED` → `ReviewCycle` + bound `ContractVersion` become `APPROVED`. For `INITIAL_APPROVAL`, uploading a signed copy (`is_signed=true`) transitions straight to `ACTIVE` (`effective_date = today` if unset).
   - For `RENEWAL`, non-reviewer Owner/Procurement records outcome (`RENEW`, `RENEGOTIATE`, `TERMINATE`) and notice proof (`sent_at`, `method`, `reference`, `notice_on_time`).
   - Reminder scheduler (`POST /notifications/run-reminders`) sends `REVIEW_DUE_SOON` 2 days before `due_date` and `REVIEW_ESCALATED` to contract owner + visible active `PROCUREMENT` users when a step is overdue or `notice_deadline <= 14 days` away and a cycle is unclosed.

## Consequences
- Single source of truth for pre-signing approvals, post-approval amendments, and renewals across backend, DB, audit, notifications, and UI.
- ADR-0002, ADR-0008 (`If-Match` / `Idempotency-Key`), and ADR-0001 (`visibility_predicate` incl. confidential isolation) remain strictly enforced.
- Proven by `backend/tests/test_review_cycles.py`, `backend/tests/test_notifications.py` (`82/82` pytest passing), and `frontend/src/test/ReviewCycles.test.tsx`, `RenewalAndReview.test.tsx` (`104/104` Vitest passing).
