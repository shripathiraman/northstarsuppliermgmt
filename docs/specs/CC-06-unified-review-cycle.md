# CC-06 – Unified ReviewCycle workflow (Initial approval, Amendment, Renewal)

> **Status:** Approved by product owner on 29 Nov 2026 (D1–D6 and O1–O6 confirmed)
>
> **Follows:** `CLAUDE.md` workflow (`spec-driven-development` → `planning-and-task-breakdown` → `incremental-implementation` + `test-driven-development`; `api-and-interface-design` and `fastapi-best-practices` for backend; `security-and-hardening` for permissions, delegation, and audit; `frontend-ui-engineering`, `ui-ux-pro-max`, and `accessibility-engineering` for UI).
> **First commit:** commit this approved spec file before starting T0.

---

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Done | `1eebbad` | Migration `0013_unified_review_cycles`, enums, ORM models, `contracts.uplift`/`auto_renewal`, C1–C8 seed & backfill |
| T1 | Done | `1eebbad` | Domain package (`backend/app/reviews/`), config thresholds, readiness evaluator & sequential step assignment |
| T2 | Done | `1eebbad` | Submit for review (`INITIAL_APPROVAL`, `AMENDMENT`, `RENEWAL`), sequential `Awaiting me` & `visibility_predicate` |
| T3 | Done | `1eebbad` | Reviewer decision API (`APPROVE`, `RETURN` + category + reason, `REJECT`), review-view diff/key-terms/checklists, Admin block (`ADMIN_CANNOT_APPROVE`) + audited delegation |
| T4 | Done | `1eebbad` | Return & resubmit loop (new version and/or response per return reason; selective re-review matrix) |
| T5 | Done | `1eebbad` | Completion paths (version `APPROVED`, initial signed copy → `ACTIVE`, amendment term apply, renewal outcome + notice proof + `/review-cycles/due`) |
| T6 | Done | `1eebbad` | Deadlines, 2-day pre-due reminders (`REVIEW_DUE_SOON`), and overdue / <=14d notice escalations (`REVIEW_ESCALATED`) |
| T7 | Done | `7da0234` | Unified UI: `ReviewCyclePanel` with round history, Submit gate & blockers, `OpenCycleModal`, `AssignStepsModal`, `ResubmitCycleModal`, `DelegateStepModal`, `RenewalOutcomeModal`, `RecordNoticeModal` |
| T8 | Done | `7da0234` | Unified UI: extended `ReviewPanelModal` (document link, "what changed" diff, key-terms card, role checklist, Approve/Return/2-step Reject, current-round `Recorded:` banner) + Vitest suite (`ReviewCycles.test.tsx`, `RenewalAndReview.test.tsx`) |
| T9 | Done | `pending final commit` | ADR-0012, OpenAPI regenerated, Postman folders 5 & 8, `docs/03–10`, `README.md`, `CHANGELOG.md`, `design-system/northstar/pages/review-cycle.md` |

**Deviations from this spec** – None (delivered end-to-end as specified).
**Verification** – Backend: `ruff check` (0 errors), `pytest -v` (**82 passed**). Frontend: `npm run typecheck`, `npm run lint`, `npm test` (**104 passed**), `npm run build` clean.

---

## 1. Why

Today Northstar has **two separate review models**:
1. `contract_approvals` (`backend/app/contracts/approver_service.py`), used for pre-signing contract approvals.
2. `renewal_cases` + `renewal_reviews` (`backend/app/renewals/service.py`), added in CC-04 to avoid colliding with `ADR-0002` post-approval locks.

Neither model has a unified start gate, sequential step progression, role-based requirement rule, structured return-response loop, explicit `Reject`, or unified UI/history:
- Contracts can be created in `IN_REVIEW` or sit in `DRAFT` with approvers already seeing `Awaiting me` before an explicit submit.
- Approvers/reviewers act in parallel without a mandatory role rule (`Legal` always; `Finance` above a configurable value threshold; `Security` for IT/Cloud/Software) or default due-date buffer.
- Return reasons are stored differently across approvals and renewals, and resubmission resets everyone rather than routing selectively to returning/affected reviewers.
- The reviewer screen lacks key terms (`uplift`, `auto_renewal`), a `"what changed"` summary against the last approved version, role-specific checklists, return categories, and `Reject`.

Unifying both into **one `ReviewCycle` model** with three purposes (`INITIAL_APPROVAL`, `AMENDMENT`, `RENEWAL`) gives every contract one lifecycle, one audit-backed history of rounds, and one review panel on screen.

---

## 2. Scope

| ID | Item | In scope |
|---|---|---|
| S1 | Unified `ReviewCycle` model with `purpose` (`INITIAL_APPROVAL \| AMENDMENT \| RENEWAL`), bound to one `contract_version_id`, statuses `OPEN → IN_REVIEW → APPROVED \| RETURNED \| REJECTED` | ✅ |
| S2 | Explicit entry gate (`Submit for review`) for owner or Procurement; disabled with specific reasons until doc uploaded, required roles assigned, and due dates valid | ✅ |
| S3 | Configurable Finance value threshold (default `100000`), always-Legal, category-triggered Security (`IT_SERVICES`, `SOFTWARE`, `CLOUD_HOSTING`) | ✅ |
| S4 | Sequential review execution; `Awaiting me` only for the **current active step** while cycle is `IN_REVIEW` | ✅ |
| S5 | Reviewer screen: document viewer, `"what changed"` summary vs last approved version, key-terms card (value, uplift, term, notice, auto-renewal), role checklist, `Approve` / `Return` (category + reason) / `Reject`, current-round `"Recorded: …"` | ✅ |
| S6 | Return loop: owner resolves via new version and/or written response to each return reason; selective re-review (returning reviewer(s) + roles whose area changed; full reset if document version changed); full visible round history | ✅ |
| S7 | Completion: all steps approved → version `APPROVED`; initial contract signed copy uploaded → `ACTIVE`; amendment applied; renewal outcome (`RENEW \| RENEGOTIATE \| TERMINATE` + notice proof date) | ✅ |
| S8 | No Admin approval on behalf of a reviewer; explicit audit-logged delegation (`POST /review-cycles/{id}/steps/{step_id}/delegate`) | ✅ |
| S9 | Deadlines: default due date = `notice_deadline - buffer`, reminder 2 days before due date, escalation to owner + Procurement lead when overdue or `notice_deadline <= 14 days` and cycle not closed | ✅ |
| S10 | Data migration from existing `contract_approvals` and `renewal_cases`/`renewal_reviews` (C1–C8) into `ReviewCycle` | ✅ |
| – | Parallel review option / multi-approver quorum per role | ❌ deferred (Sequential for V1) |
| – | AI-assisted diff summaries or AI approvals | ❌ never (AI never approves, signs, or decides) |
| – | E-signature integration, real SMTP email | ❌ simulated per `10-Real-Simulated-Backlog.md` |

---

## 3. Decisions

### Confirmed by Product Owner (29 Nov 2026)

| ID | Question | Decision |
|---|---|---|
| **D1** | Parallel or sequential review? | **Sequential** for now. Steps execute in `sequence` order (`1, 2, 3…`); only the first incomplete step is active (`IN_REVIEW`) and appears in `Awaiting me`. |
| **D2** | Does `Reject` exist? | **Yes.** `Reject` ends the cycle (`REJECTED`, requires reason) and cannot be resubmitted; a new cycle must be opened if restarted. |
| **D3** | Finance value threshold | **Configurable**, default **`100000`** (in contract currency, or configurable setting `FINANCE_REVIEW_THRESHOLD=100000`). Finance is required when `contract.value > threshold` (see O4 for `value = null`). |
| **D4** | Who resolves and who re-reviews after a `Return`? | **Owner (or Procurement) resolves & resubmits** with a new version and/or written response to each return reason. **Re-review is selective:** returning reviewer(s) + any role whose domain changed; if a new document version is uploaded, Legal + Security (if applicable) + Finance (if commercial terms/doc changed) or returning + affected reviewers re-review (see field-to-role matrix in §4.4). |
| **D5** | Can Admin approve on someone's behalf? | **No.** Admin is strictly blocked (`403 ADMIN_CANNOT_APPROVE`, audited as `PERMISSION_DENIED`). Reassignment happens only via explicit **delegation** recorded in the audit log. |
| **D6** | AI involvement | Approval, return, reject, signing, and renewal decisions **never** come from AI. |

### Confirmed extensions (O1–O6, confirmed 29 Nov 2026)

| ID | Topic | Confirmed behavior |
|---|---|---|
| **O1** | Legacy endpoints | **Replace directly** with `/review-cycles` endpoints (retire `/contracts/{id}/approvers` and `/renewals/*` review routes; update frontend, tests, OpenAPI, and Postman). |
| **O2** | `Reject` effect on contract / renewal | Cycle becomes `REJECTED` (closed, preserved in history). Contract in `INITIAL_APPROVAL` returns to/stays in `DRAFT`; contract in `AMENDMENT` stays `ACTIVE` with proposed amendment discarded; `RENEWAL` closes the cycle without changing `ACTIVE` status/expiry (a new cycle can be opened later). |
| **O3** | Signed copy → `ACTIVE` | On an `INITIAL_APPROVAL` contract whose cycle is `APPROVED`, uploading the signed copy (`is_signed=true`) transitions the contract straight to `ACTIVE` (if `effective_date` is unset, default it to `today`). |
| **O4** | `FINANCE` when `value` is null | `FINANCE` is **not required** when `contract.value` is null (`FINANCE` required only when `value > threshold`, default `100000`). |
| **O5** | Key-terms & "What changed" source | Add `uplift` (`str | None`) and `auto_renewal` (`bool`, default `False`) to `Contract` and as proposed fields on `ReviewCycle` (`AMENDMENT` / `RENEWAL`). `"What changed"` is a deterministic server-side comparison of structured contract/proposed terms + version upload `note` against the last `APPROVED` version (never AI-generated). |
| **O6** | Default due-date buffer & reminders | Default step due date = `notice_deadline - 14 days` (configurable `REVIEW_DUE_BUFFER_DAYS=14`), clamped to `max(today + 1 day, ...)` when `notice_deadline` is near; if `notice_deadline` is already in the past, due dates only require `> today`. Reminder fires **2 days before** `due_date`. Escalation fires to contract owner + active `PROCUREMENT` users when any active step is overdue OR `notice_deadline <= 14 days` and cycle is not closed. |

---

## 4. Data model, API & UI contract

### 4.1 Tech Stack & Project Structure (existing conventions)

- **Backend:** Python 3.13, FastAPI, SQLAlchemy async, Alembic (`northstar` schema) under `backend/app/`.
  - New/consolidated domain package: `backend/app/reviews/` (`models.py`, `schemas.py`, `repository.py`, `service.py`, `router.py`, `dependencies.py`, `config.py`).
  - Existing `contracts/`, `renewals/`, `notifications/` integrate with `reviews/` via service calls and shared `visibility_predicate`.
- **Frontend:** React + TypeScript + Vite + Tailwind CSS + TanStack Query under `frontend/src/`.
  - `frontend/src/api/reviews.ts`, `frontend/src/components/contracts/ReviewCyclePanel.tsx` (replacing separate `ApprovalsPanel` + renewal reviewer table), `frontend/src/components/contracts/ReviewPanelModal.tsx`, `frontend/src/components/contracts/ResubmitCycleModal.tsx`.
- **Commands:**
  - Backend: `cd backend` → `..\.venv\Scripts\ruff.exe check app tests seed.py` · `..\.venv\Scripts\alembic.exe upgrade head` · `..\.venv\Scripts\python.exe -m pytest -v`
  - Frontend: `cd frontend` → `npm run typecheck` · `npm run lint` · `npm test`
  - OpenAPI: `cd backend` → `..\.venv\Scripts\python.exe scripts\export_openapi.py`

### 4.2 Data Model (Alembic migration `0013_unified_review_cycles.py`)

1. **`contracts` additions:**
   - `uplift` (`String(100)`, nullable — e.g., `"3% CPI cap"` or `"None"`)
   - `auto_renewal` (`Boolean`, nullable=False, default `False`, server_default `false`)

2. **`review_cycles` table:**
   - `id` (UUID PK), `contract_id` (FK `contracts.id`, indexed)
   - `round_no` (`Integer`, >= 1, unique `(contract_id, round_no)`)
   - `purpose`: `INITIAL_APPROVAL | AMENDMENT | RENEWAL`
   - `status`: `OPEN | IN_REVIEW | APPROVED | RETURNED | REJECTED`
   - `contract_version_id` (FK `contract_versions.id`, nullable while `OPEN` before upload, **required** at submit)
   - `baseline_version_id` (FK `contract_versions.id`, nullable — last `APPROVED` version at cycle creation for `"what changed"` comparison)
   - `submitted_by` (FK `users.id`, nullable), `submitted_at` (`DateTime`, nullable)
   - `closed_at` (`DateTime`, nullable)
   - Proposed term changes (nullable; used for `AMENDMENT` / `RENEWAL` and `"what changed"` diff): `proposed_value`, `proposed_currency`, `proposed_expiry_date`, `proposed_notice_period_days`, `proposed_uplift`, `proposed_auto_renewal`, `change_summary` (`Text`, nullable)
   - Renewal outcome fields (nullable; populated when `purpose = RENEWAL` and cycle is `APPROVED`): `renewal_decision` (`RENEW | RENEGOTIATE | TERMINATE`), `renewal_decision_reason`, `renewal_decided_by`, `renewal_decided_at`, `notice_sent_at`, `notice_method`, `notice_reference`, `notice_on_time`
   - `version` (`Integer`, optimistic locking `If-Match`)
   - Partial unique index: at most **one active cycle** per contract (`status IN ('OPEN', 'IN_REVIEW', 'RETURNED')`).

3. **`review_steps` table (replaces `contract_approvals` and `renewal_reviews`):**
   - `id` (UUID PK), `cycle_id` (FK `review_cycles.id`), `reviewer_user_id` (FK `users.id`), `role` (`LEGAL | FINANCE | SECURITY | PROCUREMENT`)
   - `sequence` (`Integer >= 1`, unique `(cycle_id, sequence)`)
   - `status`: `PENDING | IN_REVIEW | APPROVED | RETURNED | REJECTED`
   - `due_date` (`Date`, nullable while `OPEN`, required before submit)
   - `checklist` (`JSONB`, nullable — checked item keys for this role)
   - `decision_category` (`String(50)`, nullable — e.g. `PRICING | LEGAL_TERMS | SECURITY_COMPLIANCE | MISSING_INFORMATION | OTHER`, required on `RETURNED` / `REJECTED`)
   - `decision_reason` (`Text`, nullable — required on `RETURNED` / `REJECTED`)
   - `owner_response` (`Text`, nullable — written owner response when resubmitting after a return)
   - `responded_at` (`DateTime`, nullable), `decided_at` (`DateTime`, nullable)
   - `delegated_from_user_id` (FK `users.id`, nullable), `delegated_at` (`DateTime`, nullable)

4. **`review_round_events` (or immutable round history snapshots):**
   - Every submission, decision (`APPROVE` / `RETURN` / `REJECT`), delegation, and resubmission appends an immutable row (round/attempt number, actor, role, decision, category, reason, owner response, version_no) **and** emits a standard `AuditEvent` so visible history keeps all prior return reasons and responses even across resubmissions.

### 4.3 Entry Gate & Role Rules (`Submit for review`)

`GET /api/v1/contracts/{contract_id}/review-cycles/current` returns a `readiness` object (`can_submit: bool`, `blocking_reasons: list[str]`, `required_roles: list[ApproverRole]`, `suggested_due_date: date`) so both UI and API share one source of truth:
1. A document version (`ContractVersion`) is uploaded and bound to `cycle.contract_version_id`.
2. Required roles are assigned (and no assigned reviewer is the contract owner — `SELF_APPROVAL_NOT_ALLOWED`, and no `ADMIN` or `BUSINESS_OWNER` is assigned):
   - **`LEGAL`**: always required.
   - **`FINANCE`**: required when `effective_value > settings.finance_review_threshold` (default `100000`).
   - **`SECURITY`**: required when `contract.category IN ('IT_SERVICES', 'SOFTWARE', 'CLOUD_HOSTING')`.
3. Every assigned step has a `due_date > today` (and `due_date <= contract.notice_deadline` when `contract.notice_deadline > today`).
4. Cycle status is `OPEN`.

On `POST /api/v1/review-cycles/{cycle_id}/submit` (allowed for `contract.owner_user_id`, `PROCUREMENT`, `ADMIN`):
- Validates readiness (else `422 SUBMIT_PRECONDITIONS_NOT_MET` with exact field/reason details).
- Transitions cycle `OPEN → IN_REVIEW`, sets step `sequence == 1` to `IN_REVIEW` (steps `2..N` stay `PENDING`), transitions `INITIAL_APPROVAL` contract `DRAFT → IN_REVIEW`, notifies **only step 1**, and updates `Awaiting me`.
- **While `OPEN` (Draft), `Awaiting me` is `false` for all reviewers.**

### 4.4 Reviewer Screen, Decisions & Return Loop

- **Reviewer Screen payload (`GET /api/v1/review-cycles/{cycle_id}/review-view`):**
  - Document metadata + `View source` stream link for `cycle.contract_version_id`
  - `"What changed"` structured diff vs `cycle.baseline_version_id` (terms: value, currency, start/expiry dates, notice period, uplift, auto-renewal, plus version `note`)
  - Key-terms card: `value`/`currency`, `uplift`, term (`start_date`–`expiry_date`), `notice_period_days` / `notice_deadline`, `auto_renewal`
  - Role checklist items (checked state persisted on decision):
    - `LEGAL`: `["liability", "termination", "data_protection"]`
    - `FINANCE`: `["price", "uplift", "budget"]`
    - `SECURITY`: `["data_handling", "certificates"]`
    - (`PROCUREMENT`, if assigned): `["commercial_scope", "supplier_onboarding"]`
  - Current round decision state (`"Recorded: ..."` shown **only** when decided in the current round; no pre-seeded/stale pop-ups from prior rounds).

- **Decision (`POST /api/v1/review-cycles/{cycle_id}/steps/{step_id}/decision`):**
  - Only the assigned `reviewer_user_id` of the **currently active `IN_REVIEW` step** may decide (`403 ADMIN_CANNOT_APPROVE` for Admin; `403 FORBIDDEN` for other users or out-of-turn steps).
  - Requires `If-Match` (cycle `version`) and `expected_version_id` (`409 DOCUMENT_CHANGED` if mismatched).
  - **`APPROVE`**: marks step `APPROVED`. If another `PENDING` step exists, advances next step `PENDING → IN_REVIEW` and notifies that next reviewer. If all steps are `APPROVED`:
    - Cycle → `APPROVED`, bound `ContractVersion.version_status` → `APPROVED` (previous `APPROVED` version → `SUPERSEDED`).
    - `INITIAL_APPROVAL`: contract → `APPROVED` (next action: `"Upload signed copy"`).
    - `AMENDMENT`: proposed terms apply to contract and contract remains `ACTIVE` (or next action updated).
    - `RENEWAL`: cycle → `APPROVED` (ready for owner to record outcome `RENEW | RENEGOTIATE | TERMINATE` + notice proof).
  - **`RETURN`**: requires `decision_category` and non-empty `decision_reason` (`422 RETURN_REASON_REQUIRED`). Moves cycle → `RETURNED`, step → `RETURNED`, notifies contract owner + Procurement.
  - **`REJECT`**: requires `decision_category` and non-empty `decision_reason`. Moves step → `REJECTED`, cycle → `REJECTED` (terminal), notifies owner + Procurement.

- **Return & Resubmit Loop (`POST /api/v1/review-cycles/{cycle_id}/resubmit`):**
  - Allowed for contract owner, `PROCUREMENT`, or `ADMIN` only when cycle status is `RETURNED`.
  - Precondition: either a **new `ContractVersion`** has been uploaded since the return, **or** a non-empty **`owner_response` is provided for every `RETURNED` step** (else `422 RESUBMIT_RESPONSE_OR_VERSION_REQUIRED`).
  - **Selective re-review rule:**
    - Steps that were `RETURNED` reset to `PENDING`.
    - If a **new document version** was uploaded (or `change_summary` / terms changed), reset any step whose domain is affected:
      - New document version uploaded → reset `LEGAL` (and `SECURITY` if category is IT/Cloud/Software) + any `RETURNED` steps.
      - Value / currency / uplift changed → reset `FINANCE`.
      - Dates / notice period / auto-renewal changed → reset `LEGAL` + `FINANCE` (if present).
      - Security/category changed → reset `SECURITY`.
    - Steps not affected keep their `APPROVED` status from the round; the cycle moves `RETURNED → IN_REVIEW`, rebinds `contract_version_id` to latest draft, and sets the **earliest** `PENDING` step in sequence to `IN_REVIEW` (notifying that reviewer).
    - All prior return reasons and owner responses remain visible in the cycle's round history.

### 4.5 Delegation & Deadlines

- **Delegation (`POST /api/v1/review-cycles/{cycle_id}/steps/{step_id}/delegate`):**
  - Current assigned reviewer (or `PROCUREMENT` / `ADMIN` when reviewer is unavailable) delegates a `PENDING`/`IN_REVIEW` step to another active user with the **same `UserRole`** who is not the contract owner and not already assigned on the cycle.
  - Records `delegated_from_user_id`, `delegated_at`, `reason`, and audit `REVIEW_STEP_DELEGATED`. Admin still cannot approve.
- **Deadlines & Escalations (`backend/app/notifications/service.py`):**
  - Default due date suggestion: `notice_deadline - buffer_days` (default `14` days).
  - `2 days` before `step.due_date` (when step is `IN_REVIEW` / `PENDING` in an active `IN_REVIEW` cycle): send `REVIEW_DUE_SOON` reminder (deduplicated per step + due date).
  - Escalation (`REVIEW_ESCALATED`): send to **contract owner** and **active `PROCUREMENT` users** (respecting `visibility_predicate` for confidential contracts) when an active step is **overdue** (`due_date < today`) OR `notice_deadline - today <= 14` and the cycle is not closed (`APPROVED` / `REJECTED`).

---

## 5. Tasks

- **T0 – Migration & Models:** `0013_unified_review_cycles.py` (`uplift`, `auto_renewal` on `contracts`, `review_cycles`, `review_steps`, `review_round_events`, new audit/notification enums, backfill existing C1–C8 approvals & renewals).
- **T1 – Core ReviewCycle Domain & Readiness:** `backend/app/reviews/` package, configurable `FINANCE_REVIEW_THRESHOLD` (`100000`) and `REVIEW_DUE_BUFFER_DAYS` (`14`), required-role evaluator, step assignment (`PUT /contracts/{id}/review-cycles/{cycle_id}/steps` or `/current`), readiness calculation.
- **T2 – Explicit Submit, Sequential Routing & `Awaiting me`:** `POST /review-cycles` (create `OPEN` cycle for `INITIAL_APPROVAL`, `AMENDMENT`, or `RENEWAL`), `POST /review-cycles/{id}/submit`, update `sql_awaiting_me_expr` & `visibility_predicate` so `OPEN` does not trigger `Awaiting me` and only the active sequential step does.
- **T3 – Decision Endpoint, Checklist, `Reject`, & Audited Delegation:** `GET /review-cycles/{id}/review-view` (diff + key terms + checklist), `POST /review-cycles/{id}/steps/{step_id}/decision` (`APPROVE`, `RETURN` + category, `REJECT`), Admin approval block (`403`), `POST /review-cycles/{id}/steps/{step_id}/delegate`.
- **T4 – Return & Resubmit Loop:** `POST /review-cycles/{id}/resubmit` requiring new version or response per return reason, selective step reset matrix, round history preservation.
- **T5 – Completion & Renewal Outcomes:** Initial contract signed upload → `ACTIVE`, amendment term application on approval, renewal outcome (`RENEW | RENEGOTIATE | TERMINATE`) + notice-sent proof (`sent_at`, `method`, `reference`, `notice_on_time`), AI guardrails.
- **T6 – Deadlines, 2-Day Reminders & <=14d/Overdue Escalations:** Update `notifications/service.py` reminder runner for 2-day step due reminders and owner + Procurement escalations.
- **T7 – Unified Review Cycle UI & Submit Gate:** Single `ReviewCyclePanel` with round history, purpose badge, sequential step states, `Submit for review` button disabled with explicit reasons, `Manage reviewers` / `Delegate` modal, `Resubmit` dialog.
- **T8 – Unified Reviewer Screen UI:** Update `ReviewPanelModal.tsx` with document link, `"What changed"` card, key-terms card (`value`, `uplift`, term, `notice`, `auto_renewal`), role checklist, `Approve` / `Return` (category + reason) / `Reject`, and current-round-only `"Recorded: …"` state.
- **T9 – Docs, OpenAPI, Postman & Evidence:** New ADR (`ADR-0012` or next available), `docs/03` (`US-16`), `docs/04` + `docs/openapi.yaml`, `docs/05` ER, `docs/06` flow, `docs/07` + design-system page, `docs/08`, `docs/09`, `docs/10`, Postman collection, `README.md`, `CHANGELOG.md`.

---

## 6. Acceptance criteria to add (`US-16`, `AC-16.x`)

- Entry gate: `Submit for review` blocked with exact missing reasons until version uploaded, required roles (`LEGAL`, conditional `FINANCE > threshold`, conditional `SECURITY` for IT/Cloud/Software) assigned, and due dates valid; `OPEN` cycles never appear in `Awaiting me`.
- Sequential review: only step 1 appears in `Awaiting me` after submit; step 2 appears only after step 1 approves.
- Reviewer screen: displays document, `"what changed"`, key terms incl. `uplift`/`auto_renewal`, role checklist, and `Approve` / `Return` (requires category + reason) / `Reject`; `"Recorded: …"` appears only for the current round.
- Admin & delegation: Admin decision attempt returns `403` and audits `PERMISSION_DENIED`; explicit delegation transfers step to same-role eligible user and records audit.
- Return loop: resubmit blocked without new version or response per return reason; selective re-review activates returning + affected steps; round history keeps prior return reasons.
- Completion: all steps approved → version `APPROVED`; initial contract signed upload → `ACTIVE`; renewal outcome + notice proof updates contract; `Reject` closes cycle.
- Deadlines: default due date uses buffer; 2-day reminder fires once per step/due date; escalation notifies owner + Procurement when overdue or `notice_deadline <= 14d`.

---

## 7. Tests and definition of done

- Backend: `backend/tests/test_review_cycles.py` (`test_ac_16_<n>_...`), plus updating/migrating existing approval & renewal tests to the unified model; `ruff check`, `alembic upgrade head`, `pytest -v`.
- Frontend: `frontend/src/test/ReviewCycles.test.tsx` (`it("AC-16.<n> ...")`), `npm run typecheck`, `npm run lint`, `npm test`.
- Docs: every item in `CLAUDE.md` Definition of Done updated and verified.

---

## 8. Guardrails & Boundaries

- **Always:** enforce `visibility_predicate` on every contract/cycle query (including notifications & escalations), `If-Match` (`428`/`409`), `Idempotency-Key` on creates, append-only `AuditEvent` on every write and `PERMISSION_DENIED` on every `403`/`404` leakage probe.
- **Ask first:** adding any Python/npm dependency; loosening any visibility, audit, or concurrency guard.
- **Never:** allow AI or Admin to approve, return, reject, sign, or record renewal decisions; allow contract owner to be a reviewer on their own cycle; commit secrets or weaken existing visibility/confidentiality tests.
