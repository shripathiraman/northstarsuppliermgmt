# ADR-0004: Only Admin may remove the confidential flag (decision B)

## Status
Accepted (2026-11-29)

## Context
Confidential agreements must be seen only by relevant owners and authorized reviewers (Q59). Marking a contract
confidential narrows access and is low risk. Removing the flag widens access to every Procurement user (and, under
`ALL`, every user), so it must be controlled ([ADR-0001](0001-visibility-scoped-and-confidential.md)).

## Decision
- `PROCUREMENT` and `ADMIN` may set `confidential` **false → true** (on create or `PATCH /contracts/{id}`).
- Only `ADMIN` may set it **true → false**. Any other role gets `403 CONFIDENTIAL_UNSET_ADMIN_ONLY` and a
  `PERMISSION_DENIED` audit event; nothing is saved.
- Every change records `confidential` with its new value in the `CONTRACT_UPDATED` audit.
- In the Edit dialog the checked box is disabled for non-Admins with the text "Only an Admin can remove the
  confidential flag".

## Consequences
- Access can only widen through an accountable Admin action.
- Proven by AC-1.18, AC-8.40–8.42, AC-8.46 and `backend/tests/test_contract_edit_rules.py`,
  `frontend/src/test/ContractMaintenance.test.tsx`.

## Source
Q59, Q61; product-owner decision B, CC-01 approved 29 Nov 2026.
