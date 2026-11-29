# ADR-0005: Possible duplicate contracts produce a warning, not a block (decision C)

## Status
Accepted (2026-11-29)

## Context
Procurement checks that a request is genuine and not a duplicate (Q14). "Duplication" includes two divisions
contracting the same supplier separately (Q34). But a second contract with the same supplier can be legitimate
(a separate service, an amendment, another division), and the system cannot tell the difference reliably.

## Decision
- `GET /api/v1/contracts/duplicate-check?supplier_id=…&contract_type=…&title=…` (Procurement and Admin) returns
  **open** contracts (not `TERMINATED`, expiry ≥ today) of the same supplier with the same contract type **or** a
  similar title (PostgreSQL trigram similarity > 0.4, title ≥ 3 characters), at most 10.
- The query uses `visibility_predicate`, so a contract the user cannot see – e.g. a confidential one – is never
  returned, counted or hinted at.
- The wizard shows a warning banner listing the matches. The user may continue after ticking "This is not a
  duplicate"; creation is never blocked by the server.
- `duplicate_acknowledged: true` is sent on create and recorded in the `CONTRACT_CREATED` audit.

## Consequences
- Duplicates are surfaced at the moment of creation, and the human decision is auditable.
- The check is advisory: duplicates the user cannot see (confidential) are not detected for that user.
- Supplier duplicates are a separate, blocking rule (`409 SUPPLIER_DUPLICATE`, `409 ERP_REFERENCE_DUPLICATE`).
- Proven by AC-8.52–8.57, AC-8.63, AC-8.64 and `backend/tests/test_setup_duplicates_erp.py`,
  `frontend/src/test/BacklogFeatures.test.tsx`.

## Source
Q14, Q34; CC-01 backlog item B2 "Duplicate warning (warn only)", built 29 Nov 2026 (commit `85d8a59`);
named decision C in [CC-02](../specs/CC-02-documentation-maintenance.md) T4.
