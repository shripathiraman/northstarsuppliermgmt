# CC-03 – In-App Notifications and Simulated Email Log (V1)

> **Status:** Built — 29 Nov 2026 (implementation requested by the product owner; decisions confirmed 29 Nov 2026)

> **How to run this in Claude Code (from the repo root `D:\nothstarsuppliermgmt`):**
>
> ```
> /spec   docs/specs/CC-01-contract-maintenance.md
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

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Done | `14002bc` | Migration `0009_notifications_and_email_log` (reversible; grants: `email_log` append-only) + ORM models; audit actions `REMINDERS_RUN`, `NOTIFICATION_READ` |
| T1 | Done | `2cff59d` | Repository (`ON CONFLICT DO NOTHING` dedupe, visibility-scoped reads), `notify()`, hooks in `approver_service` |
| T2 | Done | `827e274` | `run_reminders`: tightest 90/60/30 threshold once per contract + notice deadline; Monday escalation per ISO week |
| T3 | Done | `950e193`, `f58b547` | Endpoints + OpenAPI export; tests made independent of existing dev data in the fix commit |
| T4 | Done | `8abaf22` | `NotificationBell` in the header |
| T5 | Done | `4158562` | `EmailLogPage`, sidebar entry **Email log**, route `/email-log` |
| T6 | Done | see `git log` | `02`, `03` (US-12, AC-12.1–12.9), `04`, `05`, `06` (F12), `07` (S13/S14), `08`, `09`, `10`, `00` (OD-6 closed), ADR-0010, design-system `email-log.md` + `workspace.md`, Postman folder 7, README, CHANGELOG |

**Deviations from this spec / clarifications made while building**
- **Milestone recipients and burst rule** (S3 did not name them): reminders go to the contract owner and the
  next-action owner. If a contract has already crossed several thresholds at its first run, only the tightest fires
  (a 19-day contract gets the 30-day reminder, not three). The dedupe key includes `notice_deadline`, so a changed
  deadline can remind again.
- **"Overdue review"** (S4) = a `PENDING`/`IN_REVIEW` approval whose `due_date` is before today. **At risk** includes a
  passed notice deadline on a non-expired contract (BR-3). Escalation recipients = active PROCUREMENT and ADMIN users
  **who can see the contract** (D4).
- **"Approver assigned (PENDING)"** (S2a) = an approver newly added with status `PENDING`. Approvals reset to
  `PENDING` by a new document version are not notified in V1.
- **Extra AC-12.9** (run-reminders is Procurement/Admin only, `403` + `PERMISSION_DENIED`), plus a **Run reminders**
  button on the Email log page for Procurement/Admin, because no scheduler exists in V1.
- **Audit:** `NOTIFICATION_READ` is recorded for mark-read and read-all (CLAUDE.md "every write is audited");
  `REMINDERS_RUN` records each run's summary.
- **Not built:** the optional startup reminder check (§2 Out of scope) – the endpoint/button is the only trigger.
  `run-reminders` accepts no `Idempotency-Key`; `dedupe_key` makes it idempotent.
- **Email log table:** `to_user_id` is shown as the tooltip of the *To* (email) cell and `id` is shortened to
  8 characters with the full UUID in the tooltip, to keep the table readable.

**Verification** (29 Nov 2026, local PostgreSQL, seed data):
- `alembic upgrade head` → `downgrade -1` → `upgrade head` clean.
- Backend `ruff` clean; `pytest` **78 passed** (14 new in `tests/test_notifications.py`).
- Frontend `typecheck` and `lint` clean; `vitest` **90 passed** (12 new in `src/test/notifications.test.tsx`).
  One full-suite run had a single failure that did not reproduce in three later full runs or four runs of the new
  file (likely a timing flake under load; the failing test was not captured).
- OpenAPI regenerated. **Not done:** Newman run (writes to the dev DB) and a manual browser check at
  375/768/1024/1440 px; screenshots `14-notifications.png` / `15-email-log.png` still to capture.

---

## 1. Why

Discovery **Q76** (`docs/discovery/discovery-answers-81.txt`) and Open Decision **OD-6** (`docs/00-Discovery-and-Problem.md`) require telling users when they need to act rather than relying solely on the *Awaiting me* and *At risk* workspace tiles:
- Clear prompt when a task/approval is assigned or returned (`PENDING`, `RETURNED`).
- Renewal / notice reminders at **90, 60, and 30 days** before `notice_deadline`.
- **Escalation** to Procurement & Admin when a critical notice date or review is overdue / ignored (`At risk`).

Per **Q81** (`docs/10-Real-Simulated-Backlog.md`), real email/SMTP is simulated in V1. The product owner resolved **OD-6** by selecting:
1. **Real in-app notifications** persisted in PostgreSQL.
2. **Simulated email log** persisted in PostgreSQL (`email_log`) with an API and UI table.

---

## 2. Scope

### In Scope (V1)

| ID | Capability | Details |
|---|---|---|
| S1 | Data model & migration | New `northstar.notifications` and `northstar.email_log` tables (`00NN_notifications_and_email_log.py`) |
| S2 | Event-driven notifications | Trigger both in-app notification and simulated email log entry on: (a) approver assigned (`PENDING`), (b) contract returned (`RETURNED`) |
| S3 | 90 / 60 / 30-day milestone reminders | Fire **once** per contract when `days_to_notice` crosses `<= 90`, `<= 60`, or `<= 30` (Europe/Luxembourg `"today"`), deduped by `dedupe_key` |
| S4 | Monday escalation | Fire **every Monday** (Europe/Luxembourg `"today"`) for overdue reviews or `At risk` / overdue notice deadlines, notifying **Procurement & Admin**, deduped per `contract_id + ISO week` |
| S5 | Reminder runner endpoint | `POST /api/v1/notifications/run-reminders` (Admin/Procurement, idempotent/deduped) |
| S6 | In-app notifications API & UI | Header bell with unread badge, dropdown/list, one-click contract link, **Mark as read** (with `If-Match` optimistic locking) and **Mark all as read** |
| S7 | Simulated Email Log API & UI | API + UI table showing `id`, `to_user_id`, `to_email`, `subject`, `body_preview`, `contract_id`, `event_type`, `status` (`SIMULATED`), `dedupe_key`, `created_at`; **Admin** sees all, **non-admin** sees only their own |
| S8 | Strict visibility & confidentiality | `visibility_predicate` (including `is_confidential`) enforced on all notification and email log queries |

### Out of Scope (Deferred to V2)

- **Microsoft Teams integration:** Deferred until real corporate webhook/bot infrastructure is connected.
- **Real SMTP / external email delivery:** Deferred per Q81; `email_log` stands in behind a clean service boundary.
- **User notification preferences / mute / digest settings:** Deferred to V2.
- **Background cron daemon / Celery:** V1 uses `POST /api/v1/notifications/run-reminders` (and optional startup check); external scheduler integration is V2.
- **Delegation / leave-cover routing:** Deferred with OD-1.

---

## 3. Decisions

| ID | Decision | Rationale | ADR |
|---|---|---|---|
| D1 | **Channel choice (OD-6):** In-app notifications (real) + Simulated Email Log (`email_log`) | Satisfies Q76 prompts while honoring Q81 ("simulate emails") | New `ADR-0010` |
| D2 | **Reminder & escalation cadence (Option A):** `90 / 60 / 30`-day notice reminders fire once per threshold; overdue / `At risk` escalations repeat every Monday (Europe/Luxembourg `"today"`) to Procurement & Admin | Prevents daily spam for 90/60/30 milestones while ensuring ignored `At risk` items are escalated weekly | `ADR-0010` |
| D3 | **Deduplication via `dedupe_key`:** Unique constraint on `(user_id, dedupe_key)` in `notifications` and `(to_user_id, dedupe_key)` in `email_log` | Guarantees re-running `run-reminders` on the same day/week never double-sends | `ADR-0010` |
| D4 | **Confidentiality & visibility:** Enforce `visibility_predicate` on notification and email log reads | Matches `ADR-0001` and `ADR-0004`; users cannot leak-discover confidential contracts via logs | `ADR-0001`, `ADR-0004` |
| D5 | **Concurrency:** `notifications` carry `version` integer; single-item mark-read requires `If-Match` (`428`/`409`) | Consistent with `ADR-0008` | `ADR-0008` |

---

## 4. Tech Stack, Commands, Structure & Style

- **Stack:** Python 3.13, FastAPI, SQLAlchemy async, Alembic, PostgreSQL (`northstar`), React + TypeScript + Vite + Tailwind + TanStack Query.
- **Commands (from repo root):**
  - Backend lint: `cd backend; ..\.venv\Scripts\ruff.exe check app tests seed.py`
  - Backend migrate: `cd backend; ..\.venv\Scripts\alembic.exe upgrade head`
  - Backend test: `cd backend; ..\.venv\Scripts\python.exe -m pytest -v`
  - OpenAPI export: `cd backend; ..\.venv\Scripts\python.exe scripts\export_openapi.py`
  - Frontend checks: `cd frontend; npm run typecheck; npm run lint; npm test`
- **Project Structure:**
  - Backend: `backend/app/notifications/` (`router.py`, `service.py`, `repository.py`, `schemas.py`, `models.py`)
  - Frontend: `frontend/src/api/notifications.ts`, `frontend/src/components/layout/NotificationBell.tsx`, `frontend/src/pages/EmailLogPage.tsx`
  - Tests: `backend/tests/test_notifications.py`, `frontend/src/test/notifications.test.tsx`
- **Code Style & Conventions:**
  - `router → service → repository`; no business logic in routers.
  - Errors via `AppError(status, CODE, message, details)`.
  - Writes use `check_expected_version` (`If-Match`) and record append-only audit events.
  - Frontend uses `apiFetch`, `withRequestConcurrency`, `var(--color-*)` tokens, and Lucide icons.

---

## 5. Tasks (High-Level Breakdown — Detailed in Phase 2)

- **T0:** Alembic migration (`notifications`, `email_log`) + SQLAlchemy models.
- **T1:** `notifications` repository & service + hook into approver assignment (`PENDING`) and review decision (`RETURNED`).
- **T2:** 90 / 60 / 30-day milestone + Monday escalation logic in service (`run_reminders`), with `dedupe_key` idempotency.
- **T3:** API router (`GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`, `GET /email-log`, `POST /notifications/run-reminders`) + OpenAPI export + backend tests.
- **T4:** Frontend header bell, unread badge, dropdown/list, mark read / mark all read + frontend tests.
- **T5:** Frontend Simulated Email Log page/table + frontend tests.
- **T6:** Update `docs/03-Acceptance-Criteria.md`, `docs/04-API-Spec.md`, `docs/05-Data-Model.md`, `docs/06-Flows.md`, `docs/07-Screen-Designs.md`, `docs/08-Solution-Design.md`, `docs/10-Real-Simulated-Backlog.md`, `docs/adr/0010-*.md`, `CHANGELOG.md`.

---

## 6. Acceptance Criteria to Add (`US-12` in `docs/03-Acceptance-Criteria.md`)

- **AC-12.1 [API] (P):** Assigning an approver (`PENDING`) creates an in-app notification and a `SIMULATED` email log entry for that approver.
- **AC-12.2 [API] (P):** Returning a contract (`RETURNED`) creates an in-app notification and a `SIMULATED` email log entry for the contract owner.
- **AC-12.3 [API] (P):** Running reminders (`POST /api/v1/notifications/run-reminders`) creates 90 / 60 / 30-day milestone notifications & email logs once per threshold and does not duplicate on repeat runs.
- **AC-12.4 [API] (P):** Running reminders on a Monday (Europe/Luxembourg `"today"`) escalates overdue / `At risk` contracts to Procurement & Admin users, deduped per ISO week.
- **AC-12.5 [API] (P/C):** Marking a notification read requires `If-Match` (`428` missing, `409` stale) and increments `version`; `read-all` marks all visible unread notifications read.
- **AC-12.6 [API] (S):** `GET /api/v1/notifications` and `GET /api/v1/email-log` enforce `visibility_predicate` (including `is_confidential`); Admin sees all visible email logs, non-admin sees only their own (`to_user_id == current_user.id`).
- **AC-12.7 [UI] (P):** Header bell shows unread count badge, opens list with one-click contract links, and supports Mark as read / Mark all as read.
- **AC-12.8 [UI] (P/S):** Simulated Email Log table renders for all authenticated users (scoped to own emails for non-admin, all visible emails for Admin).

---

## 7. Guardrails & Boundaries

- **Always:**
  - Enforce `visibility_predicate` on every query touching contracts, notifications, or email logs.
  - Record append-only audit events for `run-reminders` and permission denials (`PERMISSION_DENIED`).
  - Run `ruff`, `pytest`, `typecheck`, `lint`, `vitest` before committing.
- **Ask first:**
  - Any change to `visibility_predicate`, audit rules, or existing contract/approval response shapes.
  - Adding new Python/npm packages.
- **Never:**
  - Send real external emails or store SMTP credentials.
  - Edit an already-applied Alembic migration.
  - Let AI features approve, sign, or renew contracts.

---

## 8. Open Questions

- None — all 5 discovery/design questions and Option A cadence were confirmed by the product owner on 29 Nov 2026.
