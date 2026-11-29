# Solution Design – Northstar Contract Workspace (MVP1)

**MVP user story:** As a user (Procurement / Legal / Finance), I want to see all my contracts grouped by Due soon, Awaiting me and At risk, with details such as owner, deadlines and next action, so that I can act before notice deadlines are missed.

**Scope:** core application only – React → FastAPI → PostgreSQL. RAG, MCP and AI integrations come later; the design leaves a clean place for them (see §1.4).

Business rules (BR-n) are defined in `01-PRD.md`. Rendered diagrams are in `img/` (SD1–SD3, ER).

---

## 1. High-Level Architecture

### 1.1 Architecture diagram

![SD1 architecture](img/SD1.png)

```mermaid
flowchart LR
    subgraph CLIENT["Browser – React + TypeScript (Vite)"]
        direction TB
        P1["LoginPage"]
        P2["WorkspacePage<br/>Sidebar · StatusTiles · SearchBar · ContractList<br/>ContractDetail · ApprovalsPanel · ActivityFeed"]
        P3["DocumentViewer · CreateContractWizard<br/>SuppliersView · UsersView (ADMIN)"]
        AC["API client<br/>fetch + JWT · React Query cache"]
        P1 --> AC
        P2 --> AC
        P3 --> AC
    end
    PM["Postman / Swagger UI<br/>(API tooling)"]
    subgraph API["FastAPI – Python"]
        direction TB
        R["Routers<br/>auth · admin_users · workspace · contracts<br/>versions · approvers · suppliers"]
        SEC["Security layer<br/>JWT check · role check (writes & ADMIN)<br/>VISIBILITY_MODE filter (reads)"]
        SVC["Services<br/>bucket · contract · version<br/>supplier · approver · user · audit"]
        REPO["Repositories<br/>SQLAlchemy"]
        STO["Storage adapter<br/>PostgreSQL BYTEA store"]
        R --> SEC --> SVC
        SVC --> REPO
        SVC --> STO
    end
    DB[("PostgreSQL (schema: northstar)<br/>users · suppliers · contracts<br/>contract_versions · contract_version_files<br/>contract_approvals · audit_events")]
    AC -- "HTTPS JSON /api/v1" --> R
    PM -- "HTTPS JSON + multipart" --> R
    REPO --> DB
    STO --> DB
```

### 1.2 Key components

| Layer | Component | Responsibility |
|---|---|---|
| **Frontend** (React + TS) | `LoginPage` | Email/password sign-in with inline email format check; stores JWT in `sessionStorage` and restores session via `/auth/me` |
| | `WorkspacePage`, `Sidebar` | Collapsible navigation shell (`Workspace`, `Contract Creation`, `Suppliers`, `ADMIN`-only `Users`), header, search bar |
| | `StatusTiles` | Due soon / Awaiting me / At risk counts; click = filter |
| | `SearchBar` | Search by ref / title / supplier (≥ 2 chars, 300 ms debounce) |
| | `ContractList` | Paged list sorted by notice deadline, bucket badges |
| | `ContractDetail` | Owner, dates, status, next action, View source, greyed-out Review contract |
| | `ApprovalsPanel`, `ActivityFeed` | Approvals with status; last 10 audit events |
| | `DocumentViewer` | PDF inline, DOCX inline preview (`mammoth` + sanitized HTML) & download, version selector, Superseded banner |
| | `CreateContractWizard`, `SuppliersView`, `QuickSupplierModal` | Modular 3-step contract creation wizard (`CreateContractWizard/`) and supplier directory with create/edit/deactivate modals (`PROCUREMENT`/`ADMIN`), searchable 249-country ISO alpha-2 dropdown, and inline country/email validation |
| | `UsersView`, `UserModal` | `ADMIN`-only user search, role/status filtering, create/edit/password reset, and self-lockout protection |
| | API client, `utils/` & Design System | Fetch wrapper (JWT, 401 redirect, React Query cache), `concurrency.ts` (`Idempotency-Key` / `If-Match`), `countries.ts`, `docxPreview.ts`, `validation.ts`, and `docs/specs/design-system/northstar/MASTER.md` CSS tokens (`index.css`) |
| **Backend** (FastAPI) | Routers | HTTP only: validate input (Pydantic, `extra="forbid"`), call a service, shape the response |
| | Security layer | `get_current_user()` (JWT); `require_role(PROCUREMENT, ADMIN)` on writes; `require_role(ADMIN)` on `/admin/users`; `visible_contracts(user)` applies `VISIBILITY_MODE` |
| | `bucket_service` | BR-1 to BR-6, BR-12: notice deadline, days to notice, bucket, awaiting_me; one `today()` in Europe/Luxembourg |
| | `contract_service`, `supplier_service`, `approver_service`, `user_service` | Business validation: dates, duplicates, no self-approval, case-insensitive user email uniqueness, self-lockout guardrails |
| | `version_service` | Type/size checks, SHA-256, next version number, supersede the previous approved version |
| | `audit_service` | Writes an append-only event for every create/update/user change/login/document view |
| | Repositories | SQLAlchemy queries; the only layer that touches the DB |
| | Storage adapter | `save()`/`open()` for files; PostgreSQL `BYTEA` (`contract_version_files`) now, object storage later |
| **Data** | PostgreSQL | Business records and document bytes in schema `northstar` (§2) |
| **Tooling** | Swagger UI (`/docs`), Postman | API inspection and automated endpoint test collection |
| | Alembic, `seed.py` | Schema migrations; the demo seed data set |

### 1.3 Key interactions

**A. Workspace load (the MVP story)**

![SD2 workspace load](img/SD2.png)

```mermaid
sequenceDiagram
    actor U as User
    participant FE as React
    participant API as FastAPI
    participant SEC as Security layer
    participant BS as bucket_service
    participant DB as PostgreSQL
    U->>FE: Sign in
    FE->>API: POST /auth/login
    API-->>FE: 200 JWT + user
    par tiles
        FE->>API: GET /workspace/summary
        API->>SEC: verify JWT, apply VISIBILITY_MODE
        SEC->>BS: count buckets for user (today = 28 Nov 2026)
        BS->>DB: one query: bucket CASE + awaiting_me EXISTS
        DB-->>BS: rows
        BS-->>FE: {due_soon:3, awaiting_me:2, at_risk:1}
    and list
        FE->>API: GET /contracts?page=1&size=25
        API->>DB: same visibility + bucket query, ordered by notice_deadline
        API-->>FE: {items:[…], total:6}
    end
    U->>FE: Click At risk tile / type "orbit"
    FE->>API: GET /contracts?bucket=AT_RISK&q=orbit
    API-->>FE: {items:[C2]}
    U->>FE: Select contract
    FE->>API: GET /contracts/{id} + GET /contracts/{id}/activity
    API-->>FE: detail + approvals + current version + events
```

**B. View source**

![SD3 view source](img/SD3.png)

```mermaid
sequenceDiagram
    actor U as User
    participant FE as React
    participant API as FastAPI
    participant DB as PostgreSQL
    U->>FE: Click View source
    FE->>API: GET /contracts/{id}/versions
    API-->>FE: [v3 APPROVED, v2 SUPERSEDED, v1 SUPERSEDED]
    FE->>API: GET /contracts/{id}/versions/{v3}/file
    API->>DB: check contract visible, version belongs to contract
    API->>DB: SELECT content FROM northstar.contract_version_files
    API->>DB: INSERT audit_events DOCUMENT_VIEWED
    API-->>FE: 200 application/pdf (inline)
```

**C. Data registration (Postman)** – supplier → contract → version → approvers. Each call runs: JWT → role check → validation → write + audit (see `06-Flows.md` F4).

### 1.4 Design principles

1. **One authorization layer.** UI calls and Postman calls go through the same security layer. Later, RAG and MCP will reuse it.
2. **Business rules live in one place.** The tile logic sits in `bucket_service` plus one SQL expression. The tile counts and the filtered list use the same query, so they always agree.
3. **Records and documents are kept apart.** Metadata lives in `contract_versions`; document bytes live in `contract_version_files` (PostgreSQL `BYTEA` behind the storage adapter). The later RAG index will be a third store, never mixed into either.
4. **Reads are open, writes are restricted.** In MVP1 anyone can read any contract; only Procurement and Admin can write.
5. **Simple to run.** Everything runs locally: `uvicorn`, `vite` and Postgres in Docker. No deployment is needed.

### 1.5 Suggested repository layout

```
northstar/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, routers, error handler
│   │   ├── config.py            # VISIBILITY_MODE, JWT secret, TZ, DB URLs
│   │   ├── auth/                # JWT, get_current_user, require_role
│   │   ├── routers/             # auth, admin_users, workspace, contracts, versions, approvers, suppliers
│   │   ├── services/            # bucket, contract, version, supplier, approver, user, audit
│   │   ├── repositories/        # SQLAlchemy queries (visibility predicate here)
│   │   ├── models/              # SQLAlchemy ORM models (schema: northstar)
│   │   ├── schemas/             # Pydantic request/response models + ValidEmail
│   │   └── storage/             # PostgresDocumentStorage
│   ├── alembic/                 # migrations (0001..0005)
│   ├── seed.py                  # demo data (today = 28 Nov 2026)
│   └── tests/                   # pytest: AC-n, Q49/Q61/Q65 & Admin Users tests, freezegun clock
├── docs/
│   └── specs/
│       └── design-system/
│           └── northstar/
│               ├── MASTER.md            # Global design tokens, typography (Plus Jakarta Sans), component specs
│               └── pages/               # Page-specific overrides (workspace.md, login.md)
├── frontend/
│   ├── index.html               # App shell + Google Fonts (Plus Jakarta Sans)
│   └── src/
│       ├── index.css            # Tailwind v4 + MASTER.md CSS variables (--color-*, --space-*, --shadow-*)
│       ├── api/                 # client.ts, auth.ts, contracts.ts, suppliers.ts, users.ts
│       ├── pages/               # LoginPage, WorkspacePage
│       ├── utils/               # concurrency.ts, countries.ts, docxPreview.ts, format.ts,
│       │                        # navigation.ts, useDebouncedValue.ts, validation.ts
│       ├── test/                # Vitest + Testing Library UI suites (9 files, 41 tests)
│       └── components/
│           ├── common/          # FieldError, PaginationBar, SearchBar, SearchableSelect, StatusTiles
│           ├── contracts/       # ActivityFeed, ApprovalsPanel, ContractDetail, ContractList,
│           │                    # CreateContractWizard/ (index, types, WizardHeader, Step2VersionUpload, Step3ApproversReview),
│           │                    # DocumentViewer
│           ├── layout/          # ProfileMenu, Sidebar
│           ├── suppliers/       # QuickSupplierModal, SuppliersView
│           └── users/           # UserModal, UsersView
├── postman/                     # Northstar-MVP1.postman_collection.json
└── docs/                        # this design set
```

---

## 2. Database Design

### 2.1 ER diagram

![ER diagram](img/ER.png)

Mermaid source: `05-Data-Model.md`.

### 2.2 Relationships

| From | To | Cardinality | Meaning |
|---|---|---|---|
| suppliers | contracts | 1 → many | A supplier has many contracts; each contract has exactly one supplier |
| users | contracts (owner) | 1 → many | Each contract has one business owner |
| users | contracts (next action) | 1 → many | Optional next-action owner |
| contracts | contract_versions | 1 → many | Versions v1, v2, v3…; at most one APPROVED |
| contract_versions | contract_version_files | 1 → 0..1 | Document bytes stored separately in PostgreSQL `BYTEA` |
| contracts | contract_approvals | 1 → many | Approvers (Procurement, Legal, Finance, Security) |
| users | contract_approvals | 1 → many | A user approves many contracts; once per contract |
| users | contract_versions (uploaded_by) | 1 → many | Who uploaded each version |
| contracts / users | audit_events | 1 → many | Every change and document view, append-only |

### 2.3 Tables and key fields

**users**

| Field | Type | Key / rule |
|---|---|---|
| id | uuid | PK |
| email | varchar(254) | unique (`uq_users_email` + functional `uq_users_lower_email` on `lower(email)`) |
| full_name | varchar(120) | not null |
| role | enum | PROCUREMENT, LEGAL, FINANCE, SECURITY, BUSINESS_OWNER, ADMIN |
| department | varchar(80) | |
| password_hash | varchar | bcrypt |
| active | boolean | default true |

**suppliers**

| Field | Type | Key / rule |
|---|---|---|
| id | uuid | PK |
| supplier_code | varchar(12) | unique, generated `SUP-0001` |
| name | varchar(150) | unique with country (case-insensitive) |
| country | char(2) | ISO 3166-1 alpha-2 |
| category | varchar(80) | not null |
| erp_reference | varchar(40) | unique, nullable |
| contact_name, contact_email | varchar | optional |
| status | enum | ACTIVE, INACTIVE (no hard delete) |
| created_at, updated_at | timestamptz | |

**contracts**

| Field | Type | Key / rule |
|---|---|---|
| id | uuid | PK |
| contract_ref | varchar(16) | unique, generated `NS-2026-0001` |
| title | varchar(200) | not null |
| supplier_id | uuid | FK → suppliers |
| owner_user_id | uuid | FK → users |
| contract_type | enum | SERVICES, LICENCE, SLA, SUPPLY, OTHER |
| status | enum | DRAFT, IN_REVIEW, APPROVED, SIGNED, ACTIVE, TERMINATED (Expired is derived) |
| start_date, effective_date, expiry_date | date | CHECK expiry_date > start_date; CHECK effective_date IS NULL OR effective_date < expiry_date |
| notice_period_days | int | CHECK ≥ 0 |
| notice_deadline | date | **generated**: expiry_date − notice_period_days (BR-1) |
| value, currency | numeric(14,2), char(3) | optional; ISO 4217 |
| next_action_text | varchar(300) | optional |
| next_action_owner_id | uuid | FK → users, nullable |
| next_action_due | date | optional |
| created_at, updated_at | timestamptz | |

**contract_versions**

| Field | Type | Key / rule |
|---|---|---|
| id | uuid | PK |
| contract_id | uuid | FK → contracts |
| version_no | int | unique with contract_id |
| version_status | enum | DRAFT, APPROVED, SUPERSEDED; partial unique index: one APPROVED per contract |
| is_signed | boolean | default false; requires completed reviews + APPROVED version |
| file_name, mime_type | varchar | PDF or DOCX only |
| size_bytes | bigint | ≤ 20 MB |
| sha256 | char(64) | integrity |
| note | varchar(500) | optional upload note |
| uploaded_by | uuid | FK → users |
| uploaded_at | timestamptz | |

**contract_version_files**

| Field | Type | Key / rule |
|---|---|---|
| version_id | uuid | PK, FK → contract_versions(id) |
| content | bytea | not null; 1 byte to 20 MB |
| created_at | timestamptz | |

**contract_approvals**

| Field | Type | Key / rule |
|---|---|---|
| id | uuid | PK |
| contract_id | uuid | FK → contracts |
| approver_user_id | uuid | FK → users; unique with contract_id; ≠ contract owner (BR-11) |
| approver_role | enum | PROCUREMENT, LEGAL, FINANCE, SECURITY |
| sequence | int | display order |
| status | enum | PENDING, IN_REVIEW, DONE, RETURNED |
| due_date | date | optional |

**audit_events**

| Field | Type | Key / rule |
|---|---|---|
| id | uuid | PK |
| entity_type, entity_id | varchar, uuid | what changed |
| contract_id | uuid | nullable; drives the activity feed |
| action | enum | SUPPLIER_CREATED, SUPPLIER_UPDATED, CONTRACT_CREATED, CONTRACT_UPDATED, VERSION_UPLOADED, APPROVERS_ASSIGNED, DOCUMENT_VIEWED, LOGIN, USER_CREATED, USER_UPDATED, PERMISSION_DENIED, APPROVAL_DECIDED, VERSION_APPROVED, SIGNED_COPY_UPLOADED |
| actor_user_id | uuid | FK → users |
| occurred_at | timestamptz | |
| details | jsonb | before/after values |

The app's DB role may only INSERT and SELECT on this table.

**Indexes:**

- `contracts(notice_deadline)` – list sort
- `contracts(owner_user_id)`
- `contract_approvals(approver_user_id, status)` – Awaiting me
- `audit_events(contract_id, occurred_at desc)` – activity feed
- trigram indexes on `contracts.title` and `suppliers.name` – search

---

## 3. API Design

**Base:** `http://localhost:8000/api/v1` · JSON · `Authorization: Bearer <JWT>` on all endpoints except login · full spec in `openapi.yaml` (served at `/docs`).

### 3.1 Endpoints

| # | Method | Endpoint | Purpose | Who | Success |
|---|---|---|---|---|---|
| 1 | POST | `/auth/login` | Sign in, get JWT | public | 200 |
| 2 | GET | `/auth/me` | Current user | any | 200 |
| 3 | GET | `/users?role=` | Users for owner/approver IDs | any | 200 |
| 4 | GET | `/workspace/summary` | Tile counts | any | 200 |
| 5 | GET | `/contracts?q=&bucket=&page=&size=` | List / search / filter | any | 200 |
| 6 | GET | `/contracts/{id}` | Contract detail | any | 200 |
| 7 | GET | `/contracts/{id}/activity?limit=10` | Activity feed | any | 200 |
| 8 | GET | `/contracts/{id}/versions` | Version history | any | 200 |
| 9 | GET | `/contracts/{id}/versions/{vid}/file` | Document stream (View source) | any | 200 |
| 10 | POST | `/suppliers` | Register supplier | Procurement, Admin | 201 |
| 11 | GET | `/suppliers?q=&status=` | List suppliers | any | 200 |
| 12 | GET | `/suppliers/{id}` | Get supplier | any | 200 |
| 13 | PATCH | `/suppliers/{id}` | Update / deactivate | Procurement, Admin | 200 |
| 14 | POST | `/contracts` | Register contract | Procurement, Admin | 201 |
| 15 | PATCH | `/contracts/{id}` | Update contract | Procurement, Admin | 200 |
| 16 | POST | `/contracts/{id}/versions` | Upload version (multipart) | Procurement, Admin | 201 |
| 17 | GET | `/contracts/{id}/approvers` | List approvers | any | 200 |
| 18 | PUT | `/contracts/{id}/approvers` | Diff-update approver list (preserves prior decisions) | Procurement, Admin | 200 |
| 19 | POST | `/contracts/{id}/approvers/decision` | Submit `DONE` or `RETURNED` review decision | Assigned approver | 200 |
| 20 | GET | `/admin/users?q=&role=&active=` | List / search users | Admin only | 200 |
| 21 | POST | `/admin/users` | Create internal user | Admin only | 201 |
| 22 | GET | `/admin/users/{id}` | Get user account | Admin only | 200 |
| 23 | PATCH | `/admin/users/{id}` | Update user, role, active state, password | Admin only | 200 |

**Why there is no DELETE in MVP1:** this is deliberate, so nothing in the audit trail can disappear.

- Suppliers are deactivated with `PATCH status=INACTIVE`, so their contracts keep a valid link.
- Contract versions are immutable (BR-10).
- Audit events are append-only.
- An approver is removed by `PUT`-ing the list without them.

If your reviewers insist on a DELETE, the safe candidate is `DELETE /contracts/{id}/approvers/{approvalId}` (204), which is audited and refused for anyone but Procurement and Admin.

**Why PATCH and not PUT for suppliers and contracts:** a partial update cannot accidentally clear a field the caller didn't send. PUT is used where a full replacement is the intent: the approver list.

### 3.2 Request / response structure

**Conventions**

| Item | Format |
|---|---|
| Dates | ISO `YYYY-MM-DD`; timestamps ISO 8601 UTC |
| IDs | UUID; human references (`NS-2026-0001`, `SUP-0001`) are generated and read-only |
| Lists | `{ "items": [...], "page": 1, "size": 25, "total": 6 }` |
| Errors | `{ "error": { "code": "…", "message": "…", "details": [ { "field": "…", "issue": "…" } ] } }` |
| Unknown or read-only fields | rejected with 422 (`notice_deadline`, `contract_ref`, `supplier_code`) |

**POST /auth/login**

```json
// request
{ "email": "meera.iyer@northstar.test", "password": "••••" }
// 200
{ "access_token": "eyJ…", "token_type": "bearer", "expires_in": 900,
  "user": { "id": "…", "full_name": "Meera Iyer", "role": "PROCUREMENT", "department": "Procurement" } }
```

**GET /workspace/summary**

```json
{ "as_of": "2026-11-28", "due_soon": 3, "awaiting_me": 2, "at_risk": 1 }
```

**GET /contracts?bucket=AT_RISK&q=orbit**

```json
{ "items": [ {
    "id": "…", "contract_ref": "NS-2026-0002", "title": "Orbit Logistics – Courier SLA",
    "supplier_name": "Orbit Logistics", "notice_deadline": "2026-12-17", "days_to_notice": 19,
    "bucket": "AT_RISK", "awaiting_me": true, "status": "IN_REVIEW" } ],
  "page": 1, "size": 25, "total": 1 }
```

**GET /contracts/{id}**

```json
{
  "id": "…", "contract_ref": "NS-2026-0001", "title": "Apex IT Services – Support Renewal",
  "supplier": { "id": "…", "supplier_code": "SUP-0001", "name": "Apex IT Services", "country": "LU" },
  "owner": { "id": "…", "full_name": "Kavya Rao", "department": "IT Operations" },
  "contract_type": "SERVICES", "status": "IN_REVIEW",
  "start_date": "2024-04-01", "expiry_date": "2027-03-31", "notice_period_days": 60,
  "notice_deadline": "2027-01-30", "days_to_notice": 63, "bucket": "DUE_SOON", "is_expired": false,
  "awaiting_me": false, "value": 185000, "currency": "EUR",
  "next_action": { "text": "Finance pricing confirmation",
                   "owner": { "id": "…", "full_name": "Sofia Marques" }, "due_date": "2026-12-15" },
  "current_version": { "id": "…", "version_no": 3, "version_status": "APPROVED",
                       "file_name": "Apex_Support_Renewal_v3.pdf" },
  "current_version_is_approved": true,
  "approvals": [
    { "approver_role": "PROCUREMENT", "approver": { "full_name": "Meera Iyer" },   "status": "DONE" },
    { "approver_role": "LEGAL",       "approver": { "full_name": "Daniel Weber" }, "status": "IN_REVIEW" },
    { "approver_role": "FINANCE",     "approver": { "full_name": "Sofia Marques" },"status": "PENDING" } ]
}
```

**POST /suppliers**

```json
// request
{ "name": "Apex IT Services", "country": "LU", "category": "IT Services",
  "erp_reference": "ERP-VEND-10421", "contact_email": "contracts@apex-it.test" }
// 201
{ "id": "…", "supplier_code": "SUP-0001", "status": "ACTIVE", "...": "…" }
// 409
{ "error": { "code": "SUPPLIER_DUPLICATE", "message": "A supplier with this name already exists in LU." } }
```

**POST /contracts**

```json
// request
{ "title": "Apex IT Services – Support Renewal", "supplier_id": "…", "owner_user_id": "…",
  "contract_type": "SERVICES", "start_date": "2024-04-01", "expiry_date": "2027-03-31",
  "notice_period_days": 60, "value": 185000, "currency": "EUR",
  "next_action_text": "Finance pricing confirmation", "next_action_owner_id": "…",
  "next_action_due": "2026-12-15" }
// 201 → same shape as GET /contracts/{id}, with contract_ref and notice_deadline generated
// 422
{ "error": { "code": "INVALID_DATE_RANGE", "message": "expiry_date must be after start_date",
             "details": [ { "field": "expiry_date", "issue": "must be > start_date" } ] } }
```

**POST /contracts/{id}/versions** (multipart/form-data: `file`, `version_status` = `DRAFT`, optional `is_signed`)

```json
// 201
{ "id": "…", "version_no": 3, "version_status": "DRAFT", "is_signed": false, "file_name": "Apex_Support_Renewal_v3.pdf",
  "mime_type": "application/pdf", "size_bytes": 421888, "sha256": "9f2c…a71e",
  "uploaded_by": { "full_name": "Meera Iyer" }, "uploaded_at": "2026-11-12T09:14:00Z" }
// 415 UNSUPPORTED_FILE_TYPE · 413 FILE_TOO_LARGE · 422 EMPTY_FILE / VERSION_APPROVAL_REQUIRES_REVIEW
```

**PUT /contracts/{id}/approvers**

```json
// request
{ "approvers": [
  { "approver_user_id": "…", "approver_role": "LEGAL",   "sequence": 1, "status": "PENDING", "due_date": "2026-12-10" },
  { "approver_user_id": "…", "approver_role": "FINANCE", "sequence": 2, "status": "PENDING" } ] }
// 200 → the saved list (retained rows keep IDs & DONE/RETURNED decisions; audit records full diff)
// 422
{ "error": { "code": "SELF_APPROVAL_NOT_ALLOWED", "message": "The contract owner cannot be an approver." } }
```

**POST /contracts/{id}/approvers/decision**

```json
// request
{ "decision": "DONE", "note": "Reviewed and approved" }
// 200 → updated approver list (promotes latest unsigned DRAFT to APPROVED when all are DONE)
```

### 3.3 Status codes used

`200` OK · `201` Created · `401` not signed in / expired · `403` role may not write · `404` not found · `409` duplicate · `413` file too large · `415` wrong file type · `422` validation / business rule · `503` storage unavailable

Full error-code list: `04-API-Spec.md` §3.

---

## 4. Out of this design (later MVPs)

- **RAG:** a document chunking + embedding pipeline and a pgvector table, reading from `contract_versions`.
- **MCP:** tools that call the same FastAPI services through the same security layer.
- **Renewal / exit workflow & UI review modal (MVP2):** UI review actions behind the **Review contract** button and a renewal decision record.
