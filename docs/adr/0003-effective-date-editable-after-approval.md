# ADR-0003: `effective_date` stays editable after approval

## Status
Accepted (2026-11-29) – a deviation from decision A, recorded in [CC-01](../specs/CC-01-contract-maintenance.md) §0

## Context
Decision A ([ADR-0002](0002-edit-rules-after-approval.md)) listed `effective_date` among the fields locked after
approval. The lifecycle rules require an effective date before a contract can become `SIGNED` or `ACTIVE`
(`422 EFFECTIVE_DATE_REQUIRED`, AC-10.23) and forbid `ACTIVE` before that date (`422 EFFECTIVE_DATE_IN_FUTURE`,
AC-10.24). Discovery: a signed copy and effective date are needed before marking Active (Q65). The effective date
is usually known only at signing, which is after approval. Locking it would block signing.

## Decision
`effective_date` is in `EDITABLE_AFTER_APPROVAL`, so it can be set on an `APPROVED`, `SIGNED` or `ACTIVE` contract.
It is still validated (`422 INVALID_EFFECTIVE_DATE` when it is not before the expiry date). Before approval it stays
a review-reset field.

## Consequences
- Signing and activation work without an amendment.
- The effective date of an approved contract can change without a new review; every change is audited
  (`CONTRACT_UPDATED` with `changed_fields`).
- Locking it after `ACTIVE` would need a new decision (a new ADR superseding this one).

## Source
Q65; AC-10.23, AC-10.24; CC-01 §0 "Deviations from this spec" (29 Nov 2026), reported to the product owner with
the CC-01 delivery.
