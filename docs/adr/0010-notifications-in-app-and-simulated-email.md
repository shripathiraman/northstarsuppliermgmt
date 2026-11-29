# ADR-0010: In-app notifications plus a simulated email log; 90/60/30 reminders and weekly escalation

## Status
Accepted (2026-11-29)

## Context
Users only learnt that they had to act from the *Awaiting me* and *At risk* tiles. Discovery Q76 asks for a clear
prompt when a review is assigned or returned, renewal / notice reminders, and escalation when a critical notice date
or review is ignored. Q81 says external systems such as email are simulated in V1. Open decision OD-6 (channel,
schedule, escalation) blocked the backlog item "Renewal alerts at 90 / 60 / 30 days and escalation".

## Decision
**Channel (OD-6).** Two channels written by one service call (`app/notifications/service.py::notify`):
- **In-app notifications (real)** – table `northstar.notifications`, shown by the header bell.
- **Simulated email (Q81)** – table `northstar.email_log` with `status = 'SIMULATED'`, shown on the Email log page.
  No SMTP, no credentials. `email_log` is append-only for `northstar_app` (`SELECT`/`INSERT`).

**Events.** In the same transaction as the change (so a rollback or an idempotent replay never sends twice):
- a newly added approver with status `PENDING` (`PUT /contracts/{id}/approvers`) → `APPROVAL_ASSIGNED` to that approver;
- a `RETURNED` decision → `CONTRACT_RETURNED` to the contract owner, including the note.

**Cadence (Option A)**, run by `POST /notifications/run-reminders` (PROCUREMENT, ADMIN; "today" in Europe/Luxembourg):
- **90 / 60 / 30-day reminders** – for non-expired contracts with 0–90 days to `notice_deadline`, only the tightest
  threshold crossed fires, once, to the owner and the next-action owner. Key
  `NOTICE_REMINDER_<n>:<contract_id>:<notice_deadline>` – a changed deadline may remind again.
- **Monday escalation** – on Mondays only, every active PROCUREMENT and ADMIN user gets one `ESCALATION` per visible,
  non-expired contract that is At risk (≤ 30 days to notice, incl. passed) or has a `PENDING`/`IN_REVIEW` review past
  its `due_date`. Key `ESCALATION:<contract_id>:<ISO year>-W<week>` – repeats weekly while the issue persists.

**Deduplication.** `UNIQUE (user_id, dedupe_key)` on `notifications` and `UNIQUE (to_user_id, dedupe_key)` on
`email_log`; inserts use `ON CONFLICT DO NOTHING`. Repeating the runner the same day or week adds nothing.

**Visibility (ADR-0001, ADR-0004).** Reads of both tables join the contract and apply `visibility_predicate`; ADMIN
sees every email row, others only their own. Escalation recipients are filtered by the same predicate, so
Procurement is never told about a confidential contract it is not assigned to.

**Concurrency (ADR-0008).** `notifications.version`; `POST /notifications/{id}/read` requires `If-Match`
(`428 IF_MATCH_REQUIRED`, `409 STALE_NOTIFICATION_VERSION`). `read-all` needs no `If-Match`. Another user's
notification → `404 NOTIFICATION_NOT_FOUND` + `PERMISSION_DENIED`.

**Audit.** New actions `REMINDERS_RUN` (with the run summary) and `NOTIFICATION_READ`.

## Consequences
- Users are prompted without changing any approval rule; AI never sends or approves anything.
- Real email, Teams, preferences/digests and a scheduler can be added behind `notify()` / `run_reminders()` without
  changing callers (V2). Until a scheduler exists someone must press **Run reminders** (or call the endpoint) daily;
  missing a Monday skips that week's escalation, and the next Monday catches up.
- The run summary counts are totals across recipients; they reveal no contract details.
- Proven by `backend/tests/test_notifications.py` (AC-12.1–12.6, AC-12.9) and
  `frontend/src/test/notifications.test.tsx` (AC-12.7, AC-12.8).

## Source
Q76, Q81, OD-6; approved spec [CC-03](../specs/CC-03-notifications.md) decisions D1–D5, confirmed by the product owner
on 29 Nov 2026 (Option A cadence).
