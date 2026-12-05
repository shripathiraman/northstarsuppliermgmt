# CC-04 – Renewal workflow and review UI (pilot journey)

> **Archived (CC-15, 5 Dec 2026):** kept for the decision trail only. The live workflow is [CC-06](../../specs/CC-06-unified-review-cycle.md).

> **Status:** Approved by product owner on 29 Nov 2026 (R1–R5 and B1–B4 confirmed) — **Superseded on 29 Nov 2026 by [CC-06 – Unified ReviewCycle workflow](../../specs/CC-06-unified-review-cycle.md) (`ADR-0012`).**
>
> **Run in Claude Code:** "Read docs/specs/CC-04-renewal-workflow-and-review-ui.md and follow it." Skills:
> spec-driven-development → planning-and-task-breakdown → incremental-implementation + test-driven-development;
> api-and-interface-design and fastapi-best-practices for T0–T4; security-and-hardening for T2–T4;
> frontend-ui-engineering, ui-ux-pro-max and accessibility-engineering for T5–T7; code-review-and-quality before
> each commit; documentation-and-adrs for T8. **Depends on:** CC-03 T0–T2 (notifications + 90/60/30 reminders) – done.
> **First commit:** commit this spec file itself before T0.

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
| T0 | Done | `a594814` | Migration + models: `renewal_cases`, `renewal_reviews`, audit actions, demo seed contract |
| T1 | Done | `7c2e514` | Start renewal (one open case per contract) |
| T2 | Done | `542ae3e` | Assign renewal reviewers + review decisions (version-bound, reason on return) |
| T3 | Done | `1d2d6e4` | Owner recommendation + authorised final decision (renew / renegotiate / terminate) |
| T4 | Done | `0bb7cf1` | Notice-sent proof + due-renewals list endpoint |
| T5 | Done | `c2e6bd8` | Review UI: "Review contract" panel for contract approvals and renewal reviews |
| T6 | Done | `f78f520` | Renewal UI: start, progress, recommendation, decision, notice |
| T7 | Done | `b58ad95` | Workspace wiring: reminder → start renewal, Awaiting me → review, `submitApprovalDecision` If-Match fix |
| T8 | Done | (this commit) | Docs, ADR-0011, ACs, Postman, test evidence |

**Scope (B1):** build T0–T8 in full, including T4 notice proof and RENEGOTIATE. If time runs short, cut T8
documentation polish last – never T4, because TERMINATE only reaches status TERMINATED through the notice step.

## 1. Why

- The business owner named **one pilot workflow**: "renewal decision and approval for an existing IT support
  contract … demonstrate an expiry alert, review, human approval and status update" (Q78, Q80).
- The trigger incident: renewal noticed 7 days before expiry, Finance and Legal on different versions,
  emergency extension (Q01, Q19). Target: zero missed notice deadlines (Q45).
- Week 8 brief slides 3 and 6: Alert + owner → current contract + clause verified version → renewal review task
  (Finance / Legal) → **human approve / return, version-bound** → updated status + audit.
- Decisions that must stay human: renew, renegotiate or terminate (Q70); no double renewal or duplicate notice
  (Q64); return goes back with a reason and the version (Q48); proof that notice went out on time (Q27).
- Today the review API exists (`POST /contracts/{id}/approvers/decision`) but the UI shows "Review contract –
  Coming in MVP2", and `submitApprovalDecision` sends no `If-Match` (it would fail with 428).

## 2. Scope

| ID | Item | In scope |
|---|---|---|
| S1 | Start a renewal case on an APPROVED / SIGNED / ACTIVE contract | ✅ |
| S2 | Renewal reviewers (Finance, Legal, Security where needed) decide DONE / RETURNED on the current version | ✅ |
| S3 | Business owner recommends RENEW / RENEGOTIATE / TERMINATE with a reason | ✅ |
| S4 | Authorised person records the final decision; contract updated (new expiry, or termination) | ✅ |
| S5 | Notice-sent proof (date, method, reference) with on-time / late flag | ✅ |
| S6 | Review UI for **both** contract approvals (existing API) and renewal reviews | ✅ |
| S7 | Due-renewals list (used by the workspace and by MCP in CC-05) | ✅ |
| – | Real email / e-signature, delegation thresholds (OD-1), value-based routing | ❌ |
| – | RAG / MCP | ❌ CC-05 |

## 3. Decisions – confirmed by product owner 29 Nov 2026

| ID | Question | Recommended | Source |
|---|---|---|---|
| **R1** | Who records the **final** renewal decision? | A user with role PROCUREMENT or ADMIN who is **not** the recommending owner and **not** a renewal reviewer (no self-approval). A named "authorised signatory" role waits for OD-1. | Q27, Q46, Q49, Q70 |
| **R2** | Is a reason mandatory on RETURNED? (closes OD-3) | **Yes** – 422 `RETURN_REASON_REQUIRED` for both contract approvals and renewal reviews | Q48, Q61 |
| **R3** | Which contracts can start a renewal? | Status APPROVED, SIGNED or ACTIVE, not expired, notice deadline within 120 days (or already passed); one OPEN case per contract (409 `RENEWAL_ALREADY_OPEN`) | Q32, Q64, Q78 |
| **R4** | What does RENEW change? | Sets a new `expiry_date` (and optionally `notice_period_days`) through the renewal decision – this is the "amendment" path that ADR-0002 points to. A new signed copy can be uploaded afterwards. | Q26, ADR-0002 |
| **R5** | Demo data | Add seed **C8 "Apex IT Services – Managed Support 2025"**, ACTIVE, expiry 31 Jan 2027, notice 60 (deadline 2 Dec 2026, At risk), owner Kavya – the Q01/Q78 story. Update AC baselines accordingly. | Q01, Q78, Q80 |

| **B1** | Build scope | Full T0–T8 (see Scope above) | PO, 29 Nov |
| **B2** | How does a case restart after a RETURNED review? | `POST /renewals/{id}/resubmit` (PROCUREMENT, ADMIN; `If-Match` on the case) – allowed only when status is OPEN after a return. Resets every review to PENDING, rebinds `contract_version_id` to the contract's current version, sets status IN_REVIEW, notifies reviewers. Audit `RENEWAL_RESUBMITTED` includes the previous return reason(s). The owner may upload a new draft version before resubmit. | PO, 29 Nov |
| **B3** | May the starter also record the final decision? | **Yes** – R1 exclusions (recommending owner, reviewers) still apply; starter is not excluded. | PO, 29 Nov |
| **B4** | Who may start a renewal? | PROCUREMENT, ADMIN, or the contract owner (as in T1). | PO, 29 Nov |

Technical decision (no approval needed): renewal reviews live in their own table so they do not collide with
ADR-0002 / `APPROVALS_LOCKED` on ACTIVE contracts.

## 4. Data model (T0)

`renewal_cases` – id, contract_id (FK), status `OPEN | IN_REVIEW | DECIDED | CANCELLED`, started_by, started_at,
reason (text), recommendation `RENEW | RENEGOTIATE | TERMINATE` (nullable), recommendation_reason,
recommended_by, recommended_at, decision (nullable, same enum), decision_reason, decided_by, decided_at,
new_expiry_date, new_notice_period_days, notice_sent_at, notice_method, notice_reference, notice_on_time (bool),
version (int, optimistic locking). Partial unique index: one row per contract where status in (OPEN, IN_REVIEW).

`renewal_reviews` – id, renewal_case_id (FK), reviewer_user_id, reviewer_role (ApproverRole), sequence, status
(`PENDING | IN_REVIEW | DONE | RETURNED`), decision_reason, contract_version_id (the version reviewed),
decided_at. Unique (renewal_case_id, reviewer_user_id).

Audit actions: `RENEWAL_STARTED`, `RENEWAL_REVIEWERS_ASSIGNED`, `RENEWAL_REVIEW_DECIDED`, `RENEWAL_RECOMMENDED`,
`RENEWAL_DECIDED`, `RENEWAL_NOTICE_RECORDED`, `RENEWAL_CANCELLED`.

Notifications (reuse CC-03 service): reviewer assigned, review returned (to owner + starter), all reviews done
(to owner), decision recorded (to owner, reviewers, Procurement).

## 5. Tasks

### T0 – Migration, models, seed
New migration `0010_renewal_cases_and_reviews.py` (reversible), ORM models in `backend/app/renewals/`
(new domain package: models, schemas, repository, service, router, dependencies). Seed C8 per R5, added
idempotently like C7.

### T1 – Start renewal
`POST /api/v1/contracts/{contract_id}/renewals` (PROCUREMENT, ADMIN, or the contract owner) with `reason`;
`Idempotency-Key`; contract `If-Match`. Rules R3. Sets the contract's next action to "Renewal review" with
owner = starter. Visibility via `valid_visible_contract`. `GET /contracts/{id}/renewals`, `GET /renewals/{id}`.

### T2 – Reviewers and review decisions
`PUT /renewals/{id}/reviewers` (PROCUREMENT, ADMIN; owner and starter cannot be reviewers; at least one FINANCE
or LEGAL) → status IN_REVIEW. `POST /renewals/{id}/reviews/decision` by the assigned reviewer only:
`decision`, `reason` (required for RETURNED – R2), `expected_version_id` (409 `DOCUMENT_CHANGED` if the current
version changed). A RETURNED review moves the case back to OPEN with the reason visible to owner and starter; it restarts only via
`POST /renewals/{id}/resubmit` (B2).
**Also apply R2 to the existing contract decision endpoint.**

### T3 – Recommendation and final decision
`POST /renewals/{id}/recommendation` (contract owner only) – allowed once all reviews are DONE.
`POST /renewals/{id}/decision` (R1) – `decision`, `reason`; RENEW requires `new_expiry_date` > current expiry;
TERMINATE sets contract next action "Send termination notice" (status TERMINATED is set when notice is recorded,
or at expiry – keep `TERMINATED` transition rules from D4); RENEGOTIATE closes the case and sets next action
"Renegotiate terms – upload new draft". Self-decision → 403 `SELF_DECISION_NOT_ALLOWED`. Double decision →
409 `RENEWAL_ALREADY_DECIDED` (Q64).

### T4 – Notice proof and due list
`POST /renewals/{id}/notice` – `sent_at`, `method` (EMAIL | LETTER | PORTAL), `reference`; `notice_on_time` =
sent_at ≤ notice_deadline; second notice → 409 `NOTICE_ALREADY_RECORDED` (Q64). `GET /renewals/due?days=90`
– visible contracts with notice deadline within N days and their renewal state (none / open / decided).

### T5 – Review UI
Replace the greyed "Review contract" button. For the signed-in user, if they hold a pending contract approval or
renewal review on the selected contract, open a **Review panel** with: supplier, amount, due date, reason for
review, the exact version under review with one-click **View source** (Q77), earlier version note if the version
changed, **Approve** and **Return** (return requires a reason). Sends `expected_version_id` + `If-Match`.
Shows the recorded outcome after submit (Q63). Others see the button hidden (role) or disabled with a reason.

### T6 – Renewal UI
Detail panel section "Renewal": Start renewal (dialog: reason), progress (reviewers and statuses), owner
recommendation dialog, decision dialog (R1 users only; RENEW asks new expiry; TERMINATE warns about notice),
notice dialog with on-time / late badge. Uses `ModalShell`, design-system page `renewal.md` (create).

### T7 – Workspace wiring
CC-03 reminder notifications link to the contract with "Start renewal"; Awaiting me includes renewal reviews;
list badge "Renewal open"; fix `submitApprovalDecision` to send `If-Match` (open defect).

### T8 – Docs
ADR-0011 (renewal model R1–R5), `03` ACs (US-13), `04` + regenerated `openapi.yaml`, `05` ER, `06` flow F12
renewal, `07` page + screenshot checklist, `08`, `09` traceability, `10` (move renewal from backlog to real),
Postman folder "7. Renewals", README demo steps, CHANGELOG.

## 6. Acceptance criteria to add (US-13, AC-13.x) – minimum

- Start: allowed on ACTIVE C8; 409 second open case; 422 on DRAFT; 404 on invisible/confidential contract.
- Reviewers: owner cannot be reviewer (422); assignment notifies reviewers.
- Review decision: only assigned reviewer (403 + PERMISSION_DENIED); RETURNED without reason → 422
  `RETURN_REASON_REQUIRED`; stale version → 409 `DOCUMENT_CHANGED`; decision records version_no in audit.
- Resubmit (B2): only after a return; resets reviews to PENDING on the current version; 409 when not OPEN-after-return;
  owner / reviewer / other roles → 403.
- Starter who is Procurement may record the final decision (B3).
- Recommendation only by owner and only after all reviews DONE.
- Final decision: recommender / reviewer → 403 `SELF_DECISION_NOT_ALLOWED`; RENEW updates expiry and
  notice deadline; second decision → 409.
- Notice: on-time vs late flag; second notice → 409.
- UI: Review panel approve/return, reason required, version shown, outcome visible after submit; renewal
  dialogs gated by role; reminder → start renewal path.
- Demo path (Q80): C8 At risk → start → Finance + Legal review → one return with reason → fix → resubmit → approve →
  owner recommends RENEW → Procurement decides → status/expiry updated → audit shows every step.

## 7. Tests and definition of done
Backend tests `backend/tests/test_renewals.py` named `test_ac_13_<n>_…`; frontend `RenewalAndReview.test.tsx`
with `it("AC-13.<n> …")`. All `CLAUDE.md` commands green. Docs per `CLAUDE.md` definition of done.

## 8. Guardrails
- AI or automation never decides, approves, signs or sends notice (Q70, Q72).
- Reuse `visibility_predicate`, `check_expected_version`, `run_idempotent`, audit and notification services.
- Do not loosen ADR-0002: the only way to change expiry after approval is a RENEW decision.
- Ask before: adding dependencies, changing existing endpoints' response shapes beyond R2.
