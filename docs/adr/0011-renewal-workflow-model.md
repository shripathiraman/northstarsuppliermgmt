# ADR-0011: Renewal workflow model, version-bound renewal reviews, and mandatory return reason

## Status
Accepted (2026-11-29)

## Context
Northstar's pilot workflow (Q78, Q80) requires taking an expiring active contract from an expiry/notice alert through a human renewal review (Finance / Legal), owner recommendation, authorised final decision (`RENEW`, `RENEGOTIATE`, or `TERMINATE`), and notice-sent proof.
Per ADR-0002, `contract_approvals` and contract dates are locked once a contract is `APPROVED` / `SIGNED` / `ACTIVE` (`APPROVALS_LOCKED`, `AMENDMENT_REQUIRED`). Reusing `contract_approvals` for renewals would collide with those guards and risk loosening post-approval edit protection.

## Decision
1. **Separate `renewals` domain (`renewal_cases` and `renewal_reviews`).**
   - A contract in `APPROVED`, `SIGNED`, or `ACTIVE` (not expired, notice deadline within 120 days or already passed) may have at most one open renewal case (`OPEN` or `IN_REVIEW`), enforced by a partial unique index `uq_renewal_cases_one_open_per_contract`.
   - `PROCUREMENT`, `ADMIN`, or the contract owner may start a renewal (B4).
2. **Version-bound renewal reviews & resubmit (B2).**
   - `PUT /renewals/{id}/reviewers` (`PROCUREMENT`, `ADMIN`) assigns reviewers (excluding contract owner and case starter; at least one `FINANCE` or `LEGAL`), binds `contract_version_id` to the current contract version, and sets status `IN_REVIEW`.
   - `POST /renewals/{id}/reviews/decision` checks `expected_version_id` (`409 DOCUMENT_CHANGED` if stale) and records `version_no` in the audit event.
   - A `RETURNED` review moves the case back to `OPEN`; it restarts only via `POST /renewals/{id}/resubmit` (`PROCUREMENT`, `ADMIN`, `If-Match`), which resets reviews to `PENDING` on the current version and audits `RENEWAL_RESUBMITTED` with previous return reasons.
3. **Mandatory return reason (R2, closes OD-3).**
   - Returning a review without a non-empty reason returns `422 RETURN_REASON_REQUIRED` on **both** `POST /renewals/{id}/reviews/decision` and `POST /contracts/{id}/approvers/decision`.
4. **Authorised final decision & no self-approval (R1, R4, B3).**
   - After all reviews are `DONE`, the contract owner submits a recommendation (`POST /renewals/{id}/recommendation`).
   - A `PROCUREMENT` or `ADMIN` user who is **not** the recommending owner and **not** a renewal reviewer records the final decision (`403 SELF_DECISION_NOT_ALLOWED` otherwise; starter is not excluded per B3; duplicate decision returns `409 RENEWAL_ALREADY_DECIDED`).
   - `RENEW` is the sole amendment path (ADR-0002 / R4) that updates `expiry_date` (and optionally `notice_period_days`) on an `ACTIVE` contract. `TERMINATE` sets next action `"Send termination notice"` and transitions the contract to `TERMINATED` only when notice proof is recorded (`POST /renewals/{id}/notice`). `RENEGOTIATE` closes the case with next action `"Renegotiate terms - upload new draft"`.
5. **Notice proof & due-renewals list.**
   - `POST /renewals/{id}/notice` records `sent_at`, `method` (`EMAIL | LETTER | PORTAL`), `reference`, and computes `notice_on_time` (`409 NOTICE_ALREADY_RECORDED` on duplicate).
   - `GET /renewals/due?days=90` lists visible contracts within N days with their renewal state (`none | open | decided`).

## Consequences
- ADR-0002 post-approval locks remain intact; `RENEW` is the controlled amendment path.
- Assigned renewal reviewers gain visibility to the contract they are reviewing in `SCOPED` mode, matching `contract_approvals` behaviour.
- Proven by `backend/tests/test_renewals.py` (`test_ac_13_1`–`test_ac_13_11`) and `frontend/src/test/RenewalAndReview.test.tsx` (`AC-13.12`–`AC-13.15`).
