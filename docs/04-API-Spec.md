# API Specification – Northstar Contract Workspace MVP1

This page is the readable narrative. The machine-readable contract is [openapi.yaml](openapi.yaml), **generated
from the code** by `backend/scripts/export_openapi.py` – never edit it by hand. FastAPI also serves the live spec at
`/docs` (Swagger UI) and `/openapi.json`. Schemas, field types and validation limits are in `openapi.yaml`;
this page covers what the schema cannot say: roles, visibility, error codes and concurrency rules.

| | |
|---|---|
| **Base URL** | `http://localhost:8000/api/v1` |
| **Auth** | `Authorization: Bearer <JWT>` on everything except `POST /auth/login` and `GET /health`. Tokens last 15 minutes (`expires_in: 900`) |
| **Write roles** | `PROCUREMENT`, `ADMIN` (dependency `require_role`); `/admin/users` is `ADMIN` only |
| **Visibility** | `VISIBILITY_MODE` = `SCOPED` (default) or `ALL`, applied by `visibility_predicate` to every contract route ([ADR-0001](adr/0001-visibility-scoped-and-confidential.md)). A contract the caller cannot see returns **404 `CONTRACT_NOT_FOUND`**, never 403, and is audited as `PERMISSION_DENIED` |
| **Error shape** | `{ "error": { "code": "UPPER_SNAKE", "message": "…", "details": [ { "field": "…", "issue": "…" } ] } }` for every 4xx/5xx. `openapi.yaml` declares it as `ErrorResponse` on each operation: 401/403 when signed in, 404 with path parameters, 409/428 with `If-Match`, 409 with `Idempotency-Key`, 422 with input, 429 on rate-limited routes (CC-15, `core/openapi_errors.py`) |

## 1. Endpoints

Roles: **any** = any signed-in user; **write** = `PROCUREMENT`, `ADMIN`; **visible** = any user who can see the contract.
Headers: **IM** = `If-Match` required, **IM?** = `If-Match` optional, **IK** = `Idempotency-Key` accepted.

### Health (CC-14, outside `/api/v1`, no session)

| Method | Path | Purpose | Roles | Headers | Story |
|---|---|---|---|---|---|
| GET | `/health` | Liveness: `{"status":"ok"}`; does not touch the database | public | – | US-24 |
| GET | `/health/ready` | Readiness: `200 {"status":"ready"}` or `503 {"status":"unavailable"}` (database `SELECT 1`, 2 s timeout) | public | – | US-24 |

### Auth and users

| Method | Path | Purpose | Roles | Headers | Story |
|---|---|---|---|---|---|
| POST | `/auth/login` | Sign in → JWT; audited `LOGIN`; 5 attempts/min per email and per client IP → `429 RATE_LIMITED` (CC-14) | public | – | US-1, US-24 |
| GET | `/auth/me` | Current user | any | – | US-1 |
| GET | `/users/lookup?role=` | Active users as `{id, full_name, role, department}` (no email), to pick owners, steps and delegates. Replaces `GET /users` (CC-15) | any | – | US-8, US-10, US-11 |
| GET | `/admin/users?q=&role=&active=&page=&size=` | List / search users, including inactive | ADMIN | – | US-11 |
| POST | `/admin/users` | Create user; audited `USER_CREATED` (no password logged) | ADMIN | IK | US-11 |
| GET | `/admin/users/{user_id}` | One user | ADMIN | – | US-11 |
| PATCH | `/admin/users/{user_id}` | Update profile, role, active state or password; audited `USER_UPDATED` | ADMIN | IM, IK | US-11 |

### Workspace

| Method | Path | Purpose | Roles | Headers | Story |
|---|---|---|---|---|---|
| GET | `/workspace/summary` | Tile counts `{as_of, due_soon, awaiting_me, at_risk}` | any (visible contracts only) | – | US-2 |
| GET | `/dashboard/summary` | Portfolio overview (CC-12): `kpis` (live value per currency, active, notice ≤ 90 days, at risk, awaiting me, open review cycles) + top-8 `needs_action` and `needs_action_total`. `at_risk`/`awaiting_me` equal `/workspace/summary`. Read-only, not audited (ADR-0019). Errors: 401 only | any (visible contracts only) | – | US-23 |
| GET | `/contracts?q=&bucket=&page=&size=` | List / search visible contracts, nearest notice deadline first, expired last, 25 per page | any | – | US-3, US-4 |
| GET | `/contracts/{contract_id}` | Detail incl. approvals, current version, `setup_incomplete` | visible | – | US-5 |
| GET | `/contracts/{contract_id}/activity?limit=` | Recent audit events | visible | – | US-5 |
| GET | `/contracts/{contract_id}/versions` | Version history, newest first | visible | – | US-6 |
| GET | `/contracts/{contract_id}/versions/{version_id}/file` | Stream the document (inline PDF, attachment DOCX); audited `DOCUMENT_VIEWED` | visible | – | US-6 |

### Suppliers and simulated ERP

| Method | Path | Purpose | Roles | Headers | Story |
|---|---|---|---|---|---|
| GET | `/suppliers?q=&status=&page=&size=` | List / search suppliers | any | – | US-7 |
| POST | `/suppliers` | Register supplier (`SUP-nnnn` generated); audited `SUPPLIER_CREATED` | write | IK | US-7 |
| GET | `/suppliers/{supplier_id}` | One supplier, incl. `erp_verified` | any | – | US-7 |
| PATCH | `/suppliers/{supplier_id}` | Update or deactivate (`status: INACTIVE`; no DELETE); audited `SUPPLIER_UPDATED` | write | IM, IK | US-7 |
| GET | `/erp/suppliers?q=` | Search the **simulated** ERP supplier master; marks records already registered | write | – | US-7 |
| GET | `/erp/suppliers/{erp_reference}` | One ERP record | write | – | US-7 |

ERP rules ([ADR-0006](adr/0006-erp-optional-simulated-master.md)): `erp_reference` is optional; without it the
supplier is `erp_verified: false` (*Unverified*). When given it must exist in ERP and name + country must match the
ERP record. `ERP_MOCK_FAIL=true` simulates an outage.

### Contracts, versions and approvers

| Method | Path | Purpose | Roles | Headers | Story |
|---|---|---|---|---|---|
| GET | `/contracts/duplicate-check?supplier_id=&contract_type=&title=` | Warn-only: open, visible contracts with the same supplier and the same type or a similar title ([ADR-0005](adr/0005-duplicate-warning-not-block.md)) | write | – | US-8 |
| POST | `/contracts` | Register contract (`DRAFT` only per CC-06; `NS-YYYY-nnnn` generated; supports `uplift`, `auto_renewal`); `duplicate_acknowledged` and `confidential` recorded in `CONTRACT_CREATED` audit | write | IK | US-8, US-16 |
| PATCH | `/contracts/{contract_id}` | Update fields under the edit rules ([ADR-0002](adr/0002-edit-rules-after-approval.md)); audited `CONTRACT_UPDATED` with `changed_fields`, `reset_reviews`, `confidential` | write + visible | IM, IK | US-8 |
| POST | `/contracts/{contract_id}/versions` | Upload PDF/DOCX as `DRAFT`, or a signed copy (`is_signed=true` → automatically activates `APPROVED` initial contracts per ADR-0012); multipart; audited `VERSION_UPLOADED` / `SIGNED_COPY_UPLOADED` | write + visible | IM, IK | US-9, US-16 |

### Unified Review Cycles (CC-06, ADR-0012)

*(Replaces retired `/contracts/{id}/approvers*`, `/contracts/{id}/submit`, and `/renewals/*` routes directly per CC-06 O1.)*

| Method | Path | Purpose | Roles | Headers | Story |
|---|---|---|---|---|---|
| GET | `/contracts/{contract_id}/review-cycles/current` | Readiness & history (`can_submit`, `blocking_reasons`, `required_roles`, `suggested_due_date`, active cycle, cycle history) | visible | – | US-16 |
| GET | `/review-cycles/due?days=90` | Visible contracts within N days of notice deadline with current cycle/renewal summary | visible | – | US-16 |
| POST | `/review-cycles` | Open a `ReviewCycle` (`INITIAL_APPROVAL`, `AMENDMENT`, or `RENEWAL`, with optional proposed terms); at most one active cycle per contract (`409 REVIEW_CYCLE_ALREADY_OPEN`); audited `REVIEW_CYCLE_CREATED` | owner or write | IK | US-16 |
| GET | `/review-cycles/{cycle_id}` | Fetch cycle details with sequential steps & round events (`ETag` = cycle `version`) | visible | – | US-16 |
| PUT | `/review-cycles/{cycle_id}/steps` | Replace step roster (`sequence`, `role`, `reviewer_user_id`, `due_date`) on an `OPEN` cycle (no self-approval) | owner or write | IM, IK | US-16 |
| POST | `/review-cycles/{cycle_id}/submit` | Explicitly start sequential review (`OPEN` → `IN_REVIEW`); enforces entry gate (`422 SUBMIT_PRECONDITIONS_NOT_MET`) and notifies step 1; audited `REVIEW_CYCLE_SUBMITTED` | owner or write | IM, IK | US-16 |
| GET | `/review-cycles/{cycle_id}/review-view` | Reviewer screen payload (document metadata, `"what changed"` diff vs baseline, key-terms card incl. `uplift`/`auto_renewal`, role checklist, `recorded_*_current_round`, `round_events`) | visible | – | US-16 |
| POST | `/review-cycles/{cycle_id}/steps/{step_id}/decision` | Assigned active-step reviewer submits `APPROVE`, `RETURN` (+ `decision_category` + `decision_reason`), or `REJECT`; `ADMIN` blocked (`403 ADMIN_CANNOT_APPROVE`); checks `expected_version_id` (`409 DOCUMENT_CHANGED`); audited `REVIEW_STEP_DECIDED` | active step reviewer (never Admin) | IM, IK | US-16 |
| POST | `/review-cycles/{cycle_id}/steps/{step_id}/delegate` | Reassign step to another active same-role user (non-owner, not already on cycle) with required reason; audited `REVIEW_STEP_DELEGATED` | step reviewer or write | IM, IK | US-16 |
| POST | `/review-cycles/{cycle_id}/resubmit` | Resubmit `RETURNED` cycle (`round + 1`) requiring new document version and/or `owner_response` per returned step; selective re-review resets only affected steps; audited `REVIEW_CYCLE_RESUBMITTED` | owner or write | IM, IK | US-16 |
| POST | `/review-cycles/{cycle_id}/renewal-decision` | Record `RENEW` / `RENEGOTIATE` / `TERMINATE` on an `APPROVED` `RENEWAL` cycle (never `ADMIN` or cycle reviewer); updates expiry on `RENEW`; audited `REVIEW_RENEWAL_DECIDED` | non-reviewer owner or Procurement | IM, IK | US-16 |
| POST | `/review-cycles/{cycle_id}/notice` | Record notice proof (`sent_at`, `method`, `reference`); sets `notice_on_time` and transitions `TERMINATE` → `TERMINATED`; audited `REVIEW_NOTICE_RECORDED` | non-Admin owner or Procurement | IM, IK | US-16 |

### Notifications and simulated email log (CC-03 + CC-06)

| Method | Path | Purpose | Roles | Headers | Story |
|---|---|---|---|---|---|
| GET | `/notifications?unread_only=&page=&size=` | Caller's notifications, newest first, plus `unread_count`; rows about contracts the caller can no longer see are hidden | any (own only) | – | US-12 |
| POST | `/notifications/{notification_id}/read` | Mark one notification read (`version` + 1, `ETag`); audited `NOTIFICATION_READ` | any (own only) | IM | US-12 |
| POST | `/notifications/read-all` | Mark all visible unread notifications read → `{ "updated": n }`; audited `NOTIFICATION_READ` | any (own only) | – | US-12 |
| POST | `/notifications/run-reminders` | Create 90/60/30 notice reminders, Monday escalations, 2-day pre-due step reminders (`REVIEW_DUE_SOON`), and overdue / <=14d notice cycle escalations (`REVIEW_ESCALATED`); audited `REMINDERS_RUN` | write | – | US-12, US-16 |
| GET | `/email-log?page=&size=` | Simulated outbound emails (`status: SIMULATED`): ADMIN sees all visible rows, others only `to_user_id` = themselves | any | – | US-12 |

Notification rules ([ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md), [ADR-0012](adr/0012-unified-review-cycle.md)): submitting or advancing sequential review steps notifies only the newly active step reviewer; a `RETURN` / `REJECT` decision notifies contract owner & creator in the same transaction. `GET /health` (no auth) returns `{"status": "ok"}`.

## 2. Concurrency and retries

Rules in [ADR-0008](adr/0008-optimistic-locking-and-idempotency.md); helpers in `backend/app/core/concurrency.py`.

| Header | Direction | Rule |
|---|---|---|
| `ETag` | response | Strong ETag of the entity's integer `version`, e.g. `"3"`; also returned as `version` in the body. Exposed to the browser via CORS |
| `If-Match` | request | Required on every update marked **IM** (`"3"` or `3`). Missing → `428 IF_MATCH_REQUIRED`; malformed → `422 INVALID_IF_MATCH`; stale → `409 STALE_CONTRACT_VERSION` / `STALE_SUPPLIER_VERSION` / `STALE_USER_VERSION` / `STALE_NOTIFICATION_VERSION` |
| `Idempotency-Key` | request | Optional on mutating calls (**IK**), 1–128 characters. Stored per user + method + path for 24 h. Same key + same payload → stored response replayed; same key + different payload → `409 IDEMPOTENCY_KEY_REUSED` |
| `Idempotency-Replayed: true` | response | The response is a replay of an earlier identical request |

The decision endpoint accepts `If-Match` but does not require it; it uses `expected_version_id` instead
(`409 DOCUMENT_CHANGED` if the document changed since the approver opened it).

## 3. Error codes

Every `AppError` raised in `backend/app`, plus the codes produced by the global handlers in
`backend/app/core/exceptions.py`. Derived by searching the code (CC-02, 29 Nov 2026); update this table with every
new code.

### 401 / 403 / 404

| HTTP | Code | Meaning | Raised in |
|---|---|---|---|
| 401 | `UNAUTHORIZED` | Token missing, invalid or expired; account inactive; wrong email or password (same message for unknown email) | `auth/` |
| 403 | `FORBIDDEN` | Role not allowed (write or ADMIN route); decision by a user who is not an assigned approver | `auth/dependencies.py`, `contracts/approver_service.py` |
| 403 | `CONFIDENTIAL_UNSET_ADMIN_ONLY` | Non-Admin tried to remove the confidential flag; audited `PERMISSION_DENIED` ([ADR-0004](adr/0004-confidential-unset-admin-only.md)) | `contracts/service.py` |
| 404 | `CONTRACT_NOT_FOUND` | Contract does not exist **or is not visible** to the caller | `contracts/` |
| 404 | `SUPPLIER_NOT_FOUND` | Supplier ID not found | `suppliers/` |
| 404 | `USER_NOT_FOUND` | `/admin/users/{id}` not found | `users/` |
| 404 | `VERSION_NOT_FOUND` | Version ID not found on this contract | `contracts/version_service.py` |
| 404 | `FILE_NOT_FOUND` | Version exists but its stored bytes are missing ("Document unavailable – contact Procurement") | `contracts/version_service.py` |
| 404 | `ERP_REFERENCE_NOT_FOUND` | `GET /erp/suppliers/{ref}` – no such ERP record | `suppliers/erp_router.py` |
| 404 | `NOTIFICATION_NOT_FOUND` | Notification does not exist, belongs to another user, or its contract is no longer visible (audited `PERMISSION_DENIED` when it exists) | `notifications/service.py` |

### 409 Conflict

| Code | Meaning | Raised in |
|---|---|---|
| `STALE_CONTRACT_VERSION`, `STALE_SUPPLIER_VERSION`, `STALE_USER_VERSION`, `STALE_NOTIFICATION_VERSION` | `If-Match` does not match the current version; reload and retry | `contracts/`, `suppliers/service.py`, `users/service.py`, `notifications/service.py` |
| `IDEMPOTENCY_KEY_REUSED` | Same `Idempotency-Key` with a different payload | `core/concurrency.py` |
| `DOCUMENT_CHANGED` | Decision sent for a document version that is no longer the latest (`expected_version_id`) | `contracts/approver_service.py` |
| `DECIDED_APPROVER_LOCKED` | Tried to remove an approver who already decided (`DONE`/`RETURNED`) | `contracts/approver_service.py` |
| `SUPPLIER_DUPLICATE` | Same supplier name (case-insensitive) in the same country | `suppliers/service.py` |
| `ERP_REFERENCE_DUPLICATE` | ERP reference already assigned to another supplier | `suppliers/service.py` |
| `USER_EMAIL_DUPLICATE` | User email already exists (case-insensitive) | `users/service.py` |
| `SELF_DEACTIVATION_FORBIDDEN` | Admin tried to deactivate their own account | `users/service.py` |
| `SELF_ROLE_CHANGE_FORBIDDEN` | Admin tried to remove their own `ADMIN` role | `users/service.py` |

### 413 / 415 / 428

| HTTP | Code | Meaning |
|---|---|---|
| 413 | `FILE_TOO_LARGE` | Upload over 20 MB |
| 415 | `UNSUPPORTED_FILE_TYPE` | Not a valid PDF or DOCX (checked by content, not extension) |
| 428 | `IF_MATCH_REQUIRED` | Update sent without `If-Match` |

### 422 Unprocessable

| Code | Meaning |
|---|---|
| `VALIDATION_ERROR` | Schema or field error (Pydantic, `extra="forbid"`); also an invalid decision value |
| `READ_ONLY_FIELD` | Client sent `notice_deadline`, `contract_ref` or `supplier_code` |
| `INVALID_IF_MATCH` | `If-Match` is not a positive integer or ETag |
| `INVALID_IDEMPOTENCY_KEY` | `Idempotency-Key` empty or longer than 128 characters |
| `INVALID_DATE_RANGE` | `expiry_date` ≤ `start_date` |
| `INVALID_EFFECTIVE_DATE` | `effective_date` ≥ `expiry_date` |
| `NOTICE_BEFORE_START` | Calculated notice deadline is before `start_date` |
| `SUPPLIER_NOT_FOUND` | Contract refers to a supplier that does not exist |
| `SUPPLIER_INACTIVE` | Contract for an inactive supplier |
| `OWNER_NOT_FOUND`, `USER_NOT_FOUND` | Referenced owner / next-action owner / approver user does not exist |
| `AMENDMENT_REQUIRED` | Date or commercial field changed on an `APPROVED`/`SIGNED`/`ACTIVE`/`TERMINATED` contract ([ADR-0002](adr/0002-edit-rules-after-approval.md)) |
| `SELF_APPROVAL_NOT_ALLOWED` | Owner in the approver list, owner deciding on their own contract, or new owner who is already an approver (BR-11) |
| `DUPLICATE_APPROVER` | Same user twice in the approver list |
| `APPROVAL_DECISION_NOT_ALLOWED` | `DONE`/`RETURNED` sent through `PUT /approvers` instead of the decision endpoint |
| `APPROVALS_LOCKED` | Approvers changed on a `SIGNED`, `ACTIVE` or `TERMINATED` contract |
| `NO_DOCUMENT_TO_APPROVE` | Decision `DONE` before any version exists |
| `VERSION_APPROVAL_REQUIRES_REVIEW` | Version uploaded directly as `APPROVED` |
| `SIGNED_COPY_REQUIRES_APPROVAL` | Signed copy uploaded before all reviews are `DONE` and a version is `APPROVED` |
| `REVIEWS_INCOMPLETE` | Status `APPROVED`/`SIGNED`/`ACTIVE` before all reviews are `DONE` |
| `APPROVED_VERSION_REQUIRED` | Status `APPROVED`/`SIGNED`/`ACTIVE` without an `APPROVED` version |
| `SIGNED_COPY_REQUIRED` | Status `SIGNED`/`ACTIVE` without a signed copy |
| `EFFECTIVE_DATE_REQUIRED` | Status `SIGNED`/`ACTIVE` without `effective_date` |
| `EFFECTIVE_DATE_IN_FUTURE` | Status `ACTIVE` before `effective_date` |
| `INVALID_STATUS_TRANSITION` | Transition not allowed (new contracts start in `DRAFT` or `IN_REVIEW`) |
| `EMPTY_FILE` | 0-byte upload |
| `ERP_REFERENCE_NOT_FOUND` | Supplier's `erp_reference` is not in the ERP master |
| `ERP_DATA_MISMATCH` | Supplier name or country differs from ERP (ERP wins) |
| `RENEWAL_ALREADY_OPEN` | 409 – An `OPEN` or `IN_REVIEW` renewal case already exists for this contract |
| `RENEWAL_NOT_ELIGIBLE` | Contract is not `APPROVED`/`SIGNED`/`ACTIVE` or is already expired |
| `RENEWAL_WINDOW_NOT_OPEN` | Notice deadline is more than 120 days away |
| `REVIEWER_CONFLICT` | Contract owner or renewal starter cannot be assigned as a reviewer |
| `REVIEWER_ROLE_REQUIRED` | Renewal reviewers must include at least one `FINANCE` or `LEGAL` user |
| `RETURN_REASON_REQUIRED` | `RETURNED` decision submitted without a non-empty reason (R2) |
| `DOCUMENT_CHANGED` | 409 – `expected_version_id` does not match the contract's current version |
| `REVIEWS_NOT_COMPLETE` | 409 – All renewal reviews must be `DONE` before recommendation or final decision |
| `SELF_DECISION_NOT_ALLOWED` | 403 – Recommending owner or renewal reviewers cannot record the final decision |
| `RENEWAL_ALREADY_DECIDED` | 409 – Final renewal decision has already been recorded |
| `NOTICE_ALREADY_RECORDED` | 409 – Notice-sent proof has already been recorded for this renewal case |

### 429 Too Many Requests (CC-14)

| Code | Meaning |
|---|---|
| `RATE_LIMITED` | 429 – Too many sign-in attempts (5/min per email and per client IP), or the per-user question budget for `/assistant/turn` + `/rag/query` is used up (10/min, 200 per business day). `Retry-After` gives the seconds to wait. Limits are settings (`LOGIN_ATTEMPTS_PER_MINUTE`, `LLM_REQUESTS_PER_MINUTE`, `LLM_REQUESTS_PER_DAY`) and are counted per API process. |

### 5xx

| HTTP | Code | Meaning |
|---|---|---|
| 500 | `INTERNAL_ERROR` | Unexpected error (no details leaked) |
| 503 | `ERP_UNAVAILABLE` | Simulated ERP outage (`ERP_MOCK_FAIL=true`) |
| 503 | `STORAGE_UNAVAILABLE` | Document storage write failed; transaction rolled back |

Fallbacks for framework `HTTPException`s: `CONFLICT` (409), `HTTP_ERROR` (other statuses).

## 4. Example payloads

### Register supplier

```http
POST /api/v1/suppliers
Idempotency-Key: 6f1c…
{
  "name": "Apex IT Services",
  "country": "LU",
  "category": "IT Services",
  "erp_reference": "ERP-VEND-10421",
  "contact_name": "Marc Schmit",
  "contact_email": "contracts@apex-it.test"
}
→ 201  ETag: "1"
{ "id": "…", "supplier_code": "SUP-0001", "status": "ACTIVE", "erp_verified": true, "version": 1, … }
```

### Register contract

```http
POST /api/v1/contracts
Idempotency-Key: 9b2e…
{
  "title": "Apex IT Services – Support Renewal",
  "supplier_id": "<SUP-0001 id>",
  "owner_user_id": "<Kavya Rao id>",
  "contract_type": "SERVICES",
  "status": "IN_REVIEW",
  "start_date": "2024-04-01",
  "expiry_date": "2027-03-31",
  "notice_period_days": 60,
  "value": 185000, "currency": "EUR",
  "next_action_text": "Finance pricing confirmation",
  "next_action_owner_id": "<Sofia Marques id>",
  "next_action_due": "2026-12-15",
  "category": "IT_SERVICES",
  "source_reference": "https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0001",
  "confidential": false,
  "duplicate_acknowledged": false
}
→ 201  ETag: "1"
{ "contract_ref": "NS-2026-0008", "notice_deadline": "2027-01-30", "bucket": "DUE_SOON", "setup_incomplete": true, … }
```

### Edit an approved contract (refused)

```http
PATCH /api/v1/contracts/{C5 id}
If-Match: "1"
{ "value": 70000 }
→ 422
{ "error": { "code": "AMENDMENT_REQUIRED",
  "message": "This contract is approved. Dates and commercial terms change through an amendment.",
  "details": [ { "field": "value", "issue": "locked after approval" } ] } }
```

### Upload version

```http
POST /api/v1/contracts/{id}/versions   (multipart/form-data)
If-Match: "4"
file=@Apex_Support_Renewal_v4.pdf
version_status=DRAFT
is_signed=false
→ 201 { "version_no": 4, "version_status": "DRAFT", "is_signed": false, "sha256": "…" }
   (a non-signed DRAFT resets prior DONE/RETURNED reviews to PENDING; an APPROVED contract returns to IN_REVIEW)
```

### Manage approvers

```http
PUT /api/v1/contracts/{id}/approvers
If-Match: "5"
{ "approvers": [
  { "approver_user_id": "<Meera>",  "approver_role": "PROCUREMENT", "sequence": 1, "status": "IN_REVIEW" },
  { "approver_user_id": "<Daniel>", "approver_role": "LEGAL",       "sequence": 2, "status": "IN_REVIEW", "due_date": "2026-12-10" },
  { "approver_user_id": "<Sofia>",  "approver_role": "FINANCE",     "sequence": 3, "status": "PENDING",   "due_date": "2026-12-15" }
]}
→ 200 [ … ]
```

### Submit approval decision

```http
POST /api/v1/contracts/{id}/approvers/decision
Idempotency-Key: 2d7a…
{ "decision": "DONE", "note": "Reviewed and approved", "expected_version_id": "<latest version id>" }
→ 200 [ … ]
```

### Duplicate check

```http
GET /api/v1/contracts/duplicate-check?supplier_id=<SUP-0001 id>&contract_type=SERVICES
→ 200 [ { "id": "…", "contract_ref": "NS-2026-0001", "title": "Apex IT Services – Support Renewal",
          "contract_type": "SERVICES", "status": "IN_REVIEW", "expiry_date": "2027-03-31" } ]
```

### Workspace summary

```http
GET /api/v1/workspace/summary        (as Meera)
→ 200 { "as_of": "2026-11-28", "due_soon": 3, "awaiting_me": 2, "at_risk": 1 }
```

### Portfolio overview (CC-12)

```http
GET /api/v1/dashboard/summary        (as Meera)
→ 200 {
  "as_of": "2026-11-28",
  "kpis": {
    "live_value": [{ "currency": "EUR", "amount": "1250000.00", "contracts": 4 }],
    "live_without_value": 1,
    "active_contracts": 5, "notice_90_days": 3, "at_risk": 1, "awaiting_me": 2, "open_review_cycles": 2
  },
  "needs_action": [
    { "contract_id": "…", "contract_ref": "NS-2026-0002", "title": "Orbit Logistics – Courier SLA",
      "supplier_name": "Orbit Logistics", "owner_name": "Meera Iyer", "status": "ACTIVE",
      "notice_deadline": "2026-11-23", "days_to_notice": -5, "reason": "AT_RISK" }
  ],
  "needs_action_total": 6
}
```

`live_value` = `SIGNED`/`ACTIVE`, non-expired contracts summed per currency (no FX, no combined total), largest first; a
contract with no value or no currency is counted in `live_without_value`. `reason` ∈ `AT_RISK | AWAITING_ME | DUE_SOON`
(most urgent wins; order AT_RISK by fewest days to notice → AWAITING_ME → DUE_SOON). `amount` is a decimal string.

### User management (ADMIN only)

```http
PATCH /api/v1/admin/users/{id}
If-Match: "2"
{ "department": "Corporate Finance", "active": false }
→ 200 { "id": "…", "department": "Corporate Finance", "active": false, "version": 3, … }
```

## 5. Postman collection

[`postman/Northstar-MVP1.postman_collection.json`](../postman/Northstar-MVP1.postman_collection.json) – folders
Auth, Suppliers, Contracts, Versions, Approvers, Workspace (incl. CC-12 `GET /dashboard/summary` 200 + 401), Notifications (CC-03). Every PATCH/PUT reads the current `ETag` in a
pre-request script and sends `If-Match`. Run with Newman as described in [09-Test-Evidence.md](09-Test-Evidence.md).

## 6. Implementation notes (FastAPI)

- Code by domain: router → service → repository (`backend/app/<domain>/`). Routers hold no business logic.
- `get_current_user()` and `require_role(...)` guard every route; `valid_visible_contract` is the dependency for
  contract sub-resources; `visibility_predicate(user)` reads `VISIBILITY_MODE`.
- `business_today()` uses `zoneinfo("Europe/Luxembourg")`; tests freeze it to 2026-11-28.
- Response headers on every API response (CC-14): `X-Request-ID` (echoed when the client sends a valid one, otherwise
  generated; also on errors), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (not on
  `/docs` and `/redoc`), and `Strict-Transport-Security` when `APP_ENV=production`. CORS exposes `ETag`,
  `Idempotency-Replayed`, `X-Request-ID` and `Retry-After`.
- Uploads: size and magic-byte checks, SHA-256, then the `contract_versions` row and `contract_version_files` bytes in
  one transaction.
- Pydantic `StrictSchema` (`extra="forbid"`) rejects read-only and unknown fields. Email fields validate syntax
  (allowing `.test`), trim and cap at 254 characters. Supplier `country` is uppercased and validated against the 249
  ISO 3166-1 alpha-2 codes.


## 7. CC-08 Documents & Text Extraction endpoints

| Method | Path | Role / Visibility | Notes |
|---|---|---|---|
| `GET` | `/api/v1/documents` | Signed-in (SQL visibility) | Filters: `owner_type`, `doc_type`, `contract_id`, `supplier_id`, `expiring_within_days`, `include_archived` (Procurement/Admin), `q`, paginated |
| `POST` | `/api/v1/documents` | M1/M4 (`Idempotency-Key`) | Multipart upload + metadata; triggers background extraction |
| `GET` | `/api/v1/documents/search` | Signed-in (SQL visibility) | `q` (≥3 chars) over `document_texts` of visible active current versions + agreements; audits `DOCUMENT_SEARCHED` |

## 8. CC-10 Knowledge Retrieval (RAG) endpoint

| Method | Path | Role / Visibility | Notes |
|---|---|---|---|
| `POST` | `/api/v1/rag/query` | Signed-in (SQL visibility + PostgreSQL RLS) | Shares the per-user question budget with the other LLM endpoint (CC-14: 10/min, 200 per business day → `429 RATE_LIMITED`). Body `{ question (3–500 chars), contract_id?, supplier_id?, mode?, strategy? }`. Returns `{ found, mode, answer, answer_kind, reason?, citations[] }`. Audits `RAG_QUERY` without question text; invisible `contract_id` returns `404 CONTRACT_NOT_FOUND` + `PERMISSION_DENIED`. |

## 9. CC-11 Northstar Assistant endpoint

| Method | Path | Role / Visibility | Notes |
|---|---|---|---|
| `POST` | `/api/v1/assistant/turn` | Signed-in (in-process services + SQL visibility + RLS) | Shares the per-user question budget with the other LLM endpoint (CC-14: 10/min, 200 per business day → `429 RATE_LIMITED`). Body `{ questions (1–6 strings, 1–500 chars), scope?: { type: "contract"|"supplier", id } }`. Routes via `GroqRouter` (with `RulesRouter` fallback) to 6 read-only tools or `refuse`. Audits `ASSISTANT_TURN` without question/answer text; invisible contract scope returns `404 CONTRACT_NOT_FOUND` + `PERMISSION_DENIED`. |
| `GET` | `/api/v1/documents/{id}` | SQL visibility | Metadata, version history, audit trail; 404 if not visible |
| `PATCH` | `/api/v1/documents/{id}` | M1/M4 (`If-Match`) | Update `title`, `description`, `expiry_date` |
| `POST` | `/api/v1/documents/{id}/versions` | M1/M4 (`If-Match`, `Idempotency-Key`) | Upload new version; supersedes previous; triggers extraction |
| `POST` | `/api/v1/documents/{id}/archive` | `PROCUREMENT`, `ADMIN` (`If-Match`) | Archive with required `reason` |
| `GET` | `/api/v1/documents/{id}/versions/{version_id}/file` | SQL visibility | Streams PDF inline / DOCX attachment; audits `DOCUMENT_VIEWED` |

New error codes: `INVALID_DOCUMENT_TYPE` (422), `EXPIRY_DATE_REQUIRED` (422), `INVALID_OWNER` (422), `DUPLICATE_FILE` (409), `DOCUMENT_NOT_FOUND` (404), `DOCUMENT_ARCHIVED` (409), `DOCUMENT_ALREADY_ARCHIVED` (409), `DOCUMENT_VERSION_CONFLICT` (409), `SEARCH_QUERY_TOO_SHORT` (422).
