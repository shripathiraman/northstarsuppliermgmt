# ADR-0008: `If-Match` required on updates, `Idempotency-Key` on creates

## Status
Accepted (2026-11-28)

## Context
When two people edit the same contract, the system must warn and never silently overwrite newer work, and keep
both actions in the audit (Q62). A refresh or retry must not record a second approval or create the same contract
twice (Q63, Q64).

## Decision
**Optimistic locking**
- `contracts`, `suppliers` and `users` carry an integer `version`, returned as a strong `ETag` (`"3"`) and in the
  body.
- Every update – `PATCH /contracts/{id}`, `POST /contracts/{id}/versions`, `PUT /contracts/{id}/approvers`,
  `PATCH /suppliers/{id}`, `PATCH /admin/users/{id}` – **requires** `If-Match` with the current version:
  missing → `428 IF_MATCH_REQUIRED`; malformed → `422 INVALID_IF_MATCH`; stale → `409 STALE_CONTRACT_VERSION`,
  `409 STALE_SUPPLIER_VERSION` or `409 STALE_USER_VERSION`. Helper: `check_expected_version` (`backend/app/core/concurrency.py`).
- Exception: `POST /contracts/{id}/approvers/decision` accepts `If-Match` but does not require it; it is protected by
  `expected_version_id` (`409 DOCUMENT_CHANGED` when the document changed since the approver opened it) and by
  idempotency.

**Idempotency**
- Creates and other mutating calls accept `Idempotency-Key` (1–128 characters, else `422 INVALID_IDEMPOTENCY_KEY`).
  `run_idempotent` stores the response per (user, method, path, key) in `northstar.idempotency_keys` for 24 hours,
  serialised with a PostgreSQL advisory lock.
- The same key and payload replays the stored response with `Idempotency-Replayed: true`; the same key with a
  different payload → `409 IDEMPOTENCY_KEY_REUSED`.
- The frontend wraps writes in `withRequestConcurrency({ ifMatch, idempotencyKey })` and keeps one key per user
  intent (`useStableIdempotencyKey`), so a retry reuses it.

## Consequences
- Lost updates and duplicate creates are prevented at the API, not only in the UI.
- Every client (Postman, future MCP tools) must read the ETag before an update.
- Proven by AC-X.1–X.5 and `backend/tests/test_concurrency_and_idempotency.py`,
  `frontend/src/test/ConcurrencyAndIdempotency.test.tsx`.

## Source
Q62, Q63, Q64; review item D7 (commit `4754850`, migration `0006_optimistic_locking_and_idempotency`).
