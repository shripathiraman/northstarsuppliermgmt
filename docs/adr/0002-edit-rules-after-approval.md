# ADR-0002: Edit rules after approval (decision A)

## Status
Accepted (2026-11-29)

## Context
Procurement must edit working details and upload new versions (Q60), and wrong dates must be fixable (Q07). But
there must be no hidden change to an approved document (Q49), and a material change needs Legal and Finance to
review again (Q26). A rejection should not restart reviews that are still valid (Q48).

## Decision
Decision A of [CC-01](../specs/CC-01-contract-maintenance.md) §3, implemented in `update_contract`
(`backend/app/contracts/service.py`):

| Contract status | Editable | Effect |
|---|---|---|
| `DRAFT`, `IN_REVIEW` | Every field of `ContractUpdate` | Changing `start_date`, `effective_date`, `expiry_date`, `notice_period_days`, `value` or `currency` resets every `DONE`/`RETURNED` approval to `PENDING`; the reset rows are recorded as `reset_approvals` in the `CONTRACT_UPDATED` audit |
| `APPROVED`, `SIGNED`, `ACTIVE`, `TERMINATED` | `title`, `next_action_text`, `next_action_owner_id`, `next_action_due`, `owner_user_id`, `category`, `source_reference`, `confidential` ([ADR-0004](0004-confidential-unset-admin-only.md)), `status` (transition rules) and `effective_date` ([ADR-0003](0003-effective-date-editable-after-approval.md)) | Any other changed field → `422 AMENDMENT_REQUIRED` "This contract is approved. Dates and commercial terms change through an amendment." Nothing is saved |

The field sets are constants (`LOCKED_AFTER_APPROVAL_STATUSES`, `EDITABLE_AFTER_APPROVAL`, `REVIEW_RESET_FIELDS`).
The review reset is one shared function, `reset_completed_reviews` (`backend/app/contracts/reviews.py`), also used
when a new draft version is uploaded; on upload an `APPROVED` contract moves back to `IN_REVIEW`.
Changing the owner to a user who is already an approver returns `422 SELF_APPROVAL_NOT_ALLOWED` (BR-11).

## Consequences
- Approved terms cannot drift silently; reviewers always approve the current terms.
- There is no amendment workflow yet, so an approved contract's dates and value cannot be changed in MVP1
  (backlog, [10](../10-Real-Simulated-Backlog.md)).
- Proven by AC-8.35–8.49 and `backend/tests/test_contract_edit_rules.py`,
  `frontend/src/test/ContractMaintenance.test.tsx`.

## Source
Q07, Q26, Q48, Q49, Q60; product-owner decision A, CC-01 approved 29 Nov 2026.
