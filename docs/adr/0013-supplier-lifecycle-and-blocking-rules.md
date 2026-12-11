# ADR-0013: Supplier Lifecycle and Blocking Rules

- **Status:** Accepted
- **Date:** 2026-12-01
- **Spec:** [CC-07 – Contract page, findability, and Supplier 360](../specs/CC-07-contract-page-and-supplier-360.md)

## Context

Previously, suppliers had only two statuses (`ACTIVE` and `INACTIVE`), with no onboarding gate for manually entered suppliers and no way to freeze a supplier with live contracts without breaking existing contract workflows or leaving orphaned live contracts.

## Decision

1. **Lifecycle state machine (S1):**
   - `ONBOARDING → ACTIVE` (Approve supplier)
   - `ACTIVE ⇄ BLOCKED` (Block / Unblock)
   - `ACTIVE ⇄ INACTIVE` (Deactivate / Reactivate)
   - Disallowed transitions return `422 INVALID_SUPPLIER_TRANSITION`.
   - Transitions to `BLOCKED`, `INACTIVE`, or leaving `BLOCKED` require a reason (10–300 chars), audited as `SUPPLIER_STATUS_CHANGED`.
2. **Starting status (S5):**
   - Suppliers created with a verified `erp_reference` start `ACTIVE`.
   - Manually entered (unverified) suppliers start `ONBOARDING` until Procurement/Admin approves them.
3. **Blocking rules (S6):**
   - Only `ACTIVE` suppliers can receive new contracts (`422 SUPPLIER_INACTIVE`, naming the supplier's status).
   - `BLOCKED` suppliers cannot open `AMENDMENT` or `RENEWAL` review cycles (`422 SUPPLIER_BLOCKED`) and cannot record a renewal decision of `RENEW` (`422 SUPPLIER_BLOCKED`).
   - `RENEGOTIATE` and `TERMINATE` remain allowed so Northstar can exit a blocked supplier.
   - Existing contracts keep their status and display a red blocked-supplier banner on the Contract page.
4. **Deactivation guard (S7):**
   - Deactivating (`INACTIVE`) a supplier with live contracts (`IN_REVIEW`, `APPROVED`, `SIGNED`, `ACTIVE`) is refused with `409 SUPPLIER_HAS_LIVE_CONTRACTS`.
   - `details.live_contract_refs` includes only contracts visible to the requesting user (`visibility_predicate`), preventing confidentiality leaks.
5. **Risk rating (S2, S3):**
   - Procurement/Admin can manually set `risk_rating` (`LOW`, `MEDIUM`, `HIGH`) and an optional `risk_note` via `PATCH /suppliers/{id}`, audited as `SUPPLIER_RISK_UPDATED`.

## Consequences

- Manual suppliers require an explicit approval step before contract creation.
- Blocked suppliers remain exitable (`TERMINATE` / `RENEGOTIATE`) while preventing accidental extensions.
- Visibility boundaries are preserved across Supplier 360 aggregates, counts, CSV export, and 409 error details.
