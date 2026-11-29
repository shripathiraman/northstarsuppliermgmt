# API Specification – Northstar Contract Workspace MVP1

The machine-readable contract is `openapi.yaml`. FastAPI also serves it at `/docs` (Swagger UI), and Postman can import it directly. This page is the readable summary.

**Base URL:** `http://localhost:8000/api/v1`
**Auth:** `Authorization: Bearer <JWT>` on everything except `POST /auth/login`
**Write roles:** `PROCUREMENT`, `ADMIN`
**Visibility (BR-7):** server setting `VISIBILITY_MODE` (**SCOPED** by default, or **ALL**). Under **SCOPED**, a user sees contracts they own, approve or hold the next action on; `PROCUREMENT` sees all non-confidential contracts; `ADMIN` sees all contracts including confidential ones. Any contract that is not visible returns **404**, never 403.

## 1. Endpoint catalogue

### Auth

| Method | Path | Purpose | Roles |
|---|---|---|---|
| POST | `/auth/login` | Sign in → JWT (15 min) | public |
| GET | `/auth/me` | Current user | any |
| GET | `/users?role=` | List active users (to pick owner / approver IDs) | any |

### User Management (ADMIN only)

| Method | Path | Purpose | Roles |
|---|---|---|---|
| GET | `/admin/users?q=&role=&active=&page=&size=` | List / search users (includes inactive accounts) | ADMIN |
| POST | `/admin/users` | Create internal user account (`USER_CREATED` audit event) | ADMIN |
| GET | `/admin/users/{id}` | Get user account details | ADMIN |
| PATCH | `/admin/users/{id}` | Update user profile, role, active state, or reset password (`USER_UPDATED`) | ADMIN |

### Contract Workspace (used by the UI)

| Method | Path | Purpose | Story |
|---|---|---|---|
| GET | `/workspace/summary` | Tile counts `{due_soon, awaiting_me, at_risk}` | US-2 |
| GET | `/contracts?q=&bucket=&page=&size=` | List / search visible contracts | US-3, US-4 |
| GET | `/contracts/{id}` | Detail: owner, dates, status, next action, approvals, current version | US-5 |
| GET | `/contracts/{id}/activity?limit=10` | Activity feed | US-5 |
| GET | `/contracts/{id}/versions` | Version history | US-6 |
| GET | `/contracts/{id}/versions/{vid}/file` | Stream the document (View source), audited | US-6 |

### Supplier Management (UI + API)

| Method | Path | Purpose | Roles |
|---|---|---|---|
| POST | `/suppliers` | Register supplier | PROCUREMENT, ADMIN |
| GET | `/suppliers?q=&status=` | List / search | any |
| GET | `/suppliers/{id}` | Get one | any |
| PATCH | `/suppliers/{id}` | Update / deactivate (`status: INACTIVE`) | PROCUREMENT, ADMIN |
| GET | `/erp/suppliers?q=` | Search the **simulated** ERP supplier master; marks records already registered | PROCUREMENT, ADMIN |
| GET | `/erp/suppliers/{erp_reference}` | One ERP record (`404 ERP_REFERENCE_NOT_FOUND`) | PROCUREMENT, ADMIN |

ERP rules: `erp_reference` is optional (no reference → `erp_verified: false`, shown as *Unverified*). When given on create/update it must exist in ERP (`422 ERP_REFERENCE_NOT_FOUND`) and name + country must match the ERP record (`422 ERP_DATA_MISMATCH`). `ERP_MOCK_FAIL=true` simulates an outage (`503 ERP_UNAVAILABLE`).

### Contract Creation (UI + API)

| Method | Path | Purpose | Roles |
|---|---|---|---|
| POST | `/contracts` | Register contract (`DRAFT` or `IN_REVIEW`); optional `duplicate_acknowledged` is recorded in the audit | PROCUREMENT, ADMIN |
| GET | `/contracts/duplicate-check?supplier_id=&contract_type=&title=` | Warn-only: open, visible contracts with the same supplier and same type or similar title | PROCUREMENT, ADMIN |
| PATCH | `/contracts/{id}` | Update contract fields (If-Match required). DRAFT/IN_REVIEW: date or commercial changes reset completed reviews. APPROVED+: dates and commercial terms → `422 AMENDMENT_REQUIRED`. Owner who is an approver → `422 SELF_APPROVAL_NOT_ALLOWED`. Confidential true → false by non-Admin → `403 CONFIDENTIAL_UNSET_ADMIN_ONLY` | PROCUREMENT, ADMIN |
| POST | `/contracts/{id}/versions` | Upload PDF/DOCX `DRAFT` or signed copy (`is_signed=true`) | PROCUREMENT, ADMIN |
| GET | `/contracts/{id}/approvers` | List approvers | visible |
| PUT | `/contracts/{id}/approvers` | Replace approver list | PROCUREMENT, ADMIN |
| POST | `/contracts/{id}/approvers/decision` | Submit assigned reviewer's `DONE` or `RETURNED` decision | assigned approver |

## 2. Example payloads

### Register supplier

```http
POST /api/v1/suppliers
{
  "name": "Apex IT Services",
  "country": "LU",
  "category": "IT Services",
  "erp_reference": "ERP-VEND-10421",
  "contact_name": "Marc Schmit",
  "contact_email": "contracts@apex-it.test"
}
→ 201 { "id": "…", "supplier_code": "SUP-0001", "status": "ACTIVE", … }
```

### Register contract

```http
POST /api/v1/contracts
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
  "source_reference": "https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0001"
}
→ 201 { "contract_ref": "NS-2026-0001", "notice_deadline": "2027-01-30", "bucket": "DUE_SOON", … }
```

### Upload version

```http
POST /api/v1/contracts/{id}/versions   (multipart/form-data)
file=@Apex_Support_Renewal_v3.pdf
version_status=DRAFT
is_signed=false
→ 201 { "version_no": 3, "version_status": "DRAFT", "is_signed": false, "sha256": "…" }
   (uploading a non-signed DRAFT resets prior DONE/RETURNED reviews to PENDING;
    the latest DRAFT is promoted to APPROVED only when all assigned approvers submit DONE)
```

### Assign approvers

```http
PUT /api/v1/contracts/{id}/approvers
{ "approvers": [
  { "approver_user_id": "<Meera>",  "approver_role": "PROCUREMENT", "sequence": 1, "status": "IN_REVIEW" },
  { "approver_user_id": "<Daniel>", "approver_role": "LEGAL",       "sequence": 2, "status": "IN_REVIEW", "due_date": "2026-12-10" },
  { "approver_user_id": "<Sofia>",  "approver_role": "FINANCE",     "sequence": 3, "status": "PENDING",   "due_date": "2026-12-15" }
]}
→ 200 [ … ]
   (diff-updates rows in place, preserves existing DONE/RETURNED decisions for retained approvers,
    locks edits on SIGNED/ACTIVE/TERMINATED contracts, and records previous/current/added/removed/updated diff in audit)
```

### Submit approval decision

```http
POST /api/v1/contracts/{id}/approvers/decision
{ "decision": "DONE", "note": "Reviewed and approved" }
→ 200 [ … ]
   (when all assigned approvers reach DONE, promotes the latest unsigned DRAFT to APPROVED,
    marks any prior APPROVED version SUPERSEDED, and moves contract status to APPROVED)
```

### Workspace summary

```http
GET /api/v1/workspace/summary        (as Meera)
→ 200 { "as_of": "2026-11-28", "due_soon": 3, "awaiting_me": 2, "at_risk": 1 }
```

### User management (ADMIN only)

```http
POST /api/v1/admin/users
{
  "full_name": "Priya Nair",
  "email": "priya.nair@northstar.test",
  "role": "FINANCE",
  "department": "FP&A",
  "password": "Northstar#User2026",
  "active": true
}
→ 201 { "id": "…", "email": "priya.nair@northstar.test", "role": "FINANCE", "active": true, … }
```

```http
PATCH /api/v1/admin/users/{id}
{
  "department": "Corporate Finance",
  "active": false
}
→ 200 { "id": "…", "department": "Corporate Finance", "active": false, … }
```

## 3. Error codes

All errors use the shape `{ "error": { "code", "message", "details": [ {field, issue} ] } }`.

| HTTP | Code | When |
|---|---|---|
| 401 | `UNAUTHORIZED` | Token missing, invalid or expired; bad login |
| 403 | `FORBIDDEN` | Role not allowed to write or access ADMIN endpoints |
| 404 | `CONTRACT_NOT_FOUND` | Contract does not exist **or is not visible** |
| 404 | `SUPPLIER_NOT_FOUND`, `VERSION_NOT_FOUND`, `FILE_NOT_FOUND`, `USER_NOT_FOUND` | Resource ID not found (`/admin/users/{id}` returns `USER_NOT_FOUND`) |
| 409 | `SUPPLIER_DUPLICATE` | Same name (case-insensitive) and same country |
| 409 | `ERP_REFERENCE_DUPLICATE` | ERP reference already used |
| 409 | `USER_EMAIL_DUPLICATE` | User email already exists (case-insensitive) |
| 409 | `SELF_DEACTIVATION_FORBIDDEN` | Admin attempted to deactivate their own account |
| 409 | `SELF_ROLE_CHANGE_FORBIDDEN` | Admin attempted to remove their own `ADMIN` role |
| 409 | `DECIDED_APPROVER_LOCKED` | Attempted to remove an approver who has already decided (`DONE` or `RETURNED`) |
| 413 | `FILE_TOO_LARGE` | > 20 MB |
| 415 | `UNSUPPORTED_FILE_TYPE` | Not PDF/DOCX (checked by content sniffing, not by extension) |
| 422 | `VALIDATION_ERROR` | Schema / field errors |
| 422 | `INVALID_DATE_RANGE` | expiry_date ≤ start_date |
| 422 | `INVALID_EFFECTIVE_DATE` | effective_date ≥ expiry_date |
| 422 | `NOTICE_BEFORE_START` | Calculated notice deadline < start_date |
| 422 | `SUPPLIER_INACTIVE` | Contract linked to an inactive supplier |
| 422 | `OWNER_NOT_FOUND`, `USER_NOT_FOUND` | Unknown user ID |
| 422 | `READ_ONLY_FIELD` | Client sent `notice_deadline`, `contract_ref` or `supplier_code` |
| 422 | `SELF_APPROVAL_NOT_ALLOWED` | Owner in approver list or attempted self-decision (BR-11) |
| 422 | `DUPLICATE_APPROVER` | Same user twice |
| 422 | `APPROVAL_DECISION_NOT_ALLOWED` | Attempted to set `DONE` or `RETURNED` via `PUT /approvers` |
| 422 | `APPROVALS_LOCKED` | Attempted to modify approvers on a `SIGNED`, `ACTIVE`, or `TERMINATED` contract |
| 422 | `NO_DOCUMENT_TO_APPROVE` | Reviewer submitted `DONE` before any version was uploaded |
| 422 | `VERSION_APPROVAL_REQUIRES_REVIEW` | Attempted to upload a version directly as `APPROVED` |
| 422 | `SIGNED_COPY_REQUIRES_APPROVAL` | Attempted to upload `is_signed=true` before all reviews are `DONE` and a version is `APPROVED` |
| 422 | `REVIEWS_INCOMPLETE` | Attempted to set `APPROVED`/`SIGNED`/`ACTIVE` before all assigned reviews are `DONE` |
| 422 | `APPROVED_VERSION_REQUIRED` | Attempted to set `APPROVED`/`SIGNED`/`ACTIVE` without an `APPROVED` version |
| 422 | `SIGNED_COPY_REQUIRED` | Attempted to set `SIGNED` or `ACTIVE` without a signed version (`is_signed=true`) |
| 422 | `EFFECTIVE_DATE_REQUIRED` | Attempted to set `SIGNED` or `ACTIVE` without `effective_date` |
| 422 | `EFFECTIVE_DATE_IN_FUTURE` | Attempted to set `ACTIVE` when `effective_date > today` |
| 422 | `INVALID_STATUS_TRANSITION` | Disallowed contract status transition |
| 422 | `EMPTY_FILE` | 0-byte upload |
| 503 | `STORAGE_UNAVAILABLE` | Document storage write failed (transaction rolled back) |

## 4. Postman collection outline

Folders, run in order with collection variables `{{token_meera}}`, `{{token_daniel}}` and so on:

1. **Auth** – log in as each seed user; bad password; no token.
2. **Suppliers** – create; duplicate (409); missing field (422); Legal create (403); deactivate.
3. **Contracts** – create; bad date range; notice before start; inactive supplier; send `notice_deadline` (422); Finance create (403).
4. **Versions** – upload PDF/DOCX `DRAFT` versions; `.exe` (415); 21 MB (413); empty (422).
5. **Approvers** – assign; self-approval (422); duplicate (422); Business owner (403).
6. **Workspace** – summary per user matches the count table in `03-Acceptance-Criteria.md`; bucket filters; search; Daniel → C5 detail and file (200 under ALL; a separate SCOPED run expects 404).

## 5. Implementation notes (FastAPI)

- A single dependency, `get_current_user()`, plus a single repository function, `visible_contracts(user)`, which reads `settings.VISIBILITY_MODE` (ALL | SCOPED). It is used by the list, summary, detail, activity, versions and file routes.
- `today()` comes from one helper using `zoneinfo("Europe/Luxembourg")`. Tests freeze it to 2026-11-28.
- Uploads: stream to a temp file, check size and magic bytes, compute SHA-256, then write the `contract_versions` metadata row and `contract_version_files` BYTEA bytes in one DB transaction. Delete the temp file on completion or failure.
- Pydantic models use `extra="forbid"`, so read-only and unknown fields are rejected.
- All email fields (`LoginRequest.email`, `UserCreate.email`, `UserUpdate.email`, `SupplierCreate.contact_email`, `SupplierUpdate.contact_email`) validate RFC syntax (allowing `.test` domains), trim whitespace, enforce max length `254`, and surface clean `422 VALIDATION_ERROR` messages without Pydantic `"Value error, "` prefixes.
- `SupplierCreate.country` and `SupplierUpdate.country` trim and uppercase input, validate against all 249 official ISO 3166-1 alpha-2 country codes (`countries.py`), and return `422 VALIDATION_ERROR` (`field: "country"`) with `"Country is mandatory."` for blank/`null` values or `"Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US)."` for invalid codes.
