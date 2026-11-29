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
        P2["WorkspacePage<br/>StatusTiles · SearchBar · ContractList<br/>ContractDetail · ApprovalsPanel · ActivityFeed"]
        P3["DocumentViewer<br/>(View source + version history)"]
        AC["API client<br/>fetch + JWT · React Query cache"]
        P1 --> AC
        P2 --> AC
        P3 --> AC
    end
    PM["Postman / Swagger UI<br/>(local/staging API docs)"]
    subgraph API["FastAPI – Python"]
        direction TB
        APP["app/main.py<br/>FastAPI setup + router registration"]
        R["app/routers<br/>auth · health · API router composition"]
        SEC["app/auth<br/>JWT · role guard · visibility predicate"]
        SCH["app/schemas<br/>Pydantic request / response models"]
        SVC["Implemented feature routers and services<br/>workspace · contracts · suppliers · documents"]
        DBL["app/database.py<br/>async SQLAlchemy sessions"]
        APP --> R
        R --> SEC
        R --> SCH
        R --> SVC
        SVC --> DBL
        R --> DBL
    end
    DB[("PostgreSQL<br/>users · suppliers · contracts · contract_approvals<br/>contract_versions · audit_events")]
    FS[("Local file store<br/>PDF / DOCX versions")]
    AC -- "HTTPS JSON /api/v1" --> R
    PM -- "HTTPS JSON + multipart" --> R
    DBL --> DB
    SVC -- "document operations" --> FS
```

### 1.2 Key components

| Layer | Component | Responsibility |
|---|---|---|
| **Frontend** (React + TS) | `LoginPage` | Email/password sign-in; stores the JWT in memory |
| | `WorkspacePage` | Shell: header with user + role, search bar, three panels |
| | `StatusTiles` | Due soon / Awaiting me / At risk counts; click = filter |
| | `SearchBar` | Search by ref / title / supplier (≥ 2 chars, 300 ms debounce) |
| | `ContractList` | Paged list sorted by notice deadline, bucket badges |
| | `ContractDetail` | Owner, dates, status, next action, View source, greyed-out Review contract |
| | `ApprovalsPanel`, `ActivityFeed` | Approvals with status; last 10 audit events |
| | `DocumentViewer` | PDF inline, DOCX download, version selector, Superseded banner |
| | API client | One fetch wrapper: adds the token; on 401, back to login; React Query caching |
| **Backend** (FastAPI) | `app/main.py`, `app/routers/` | App initialization, shared error handlers, health/auth endpoints, and `/api/v1` composition for workspace, contract, supplier, approval, and version routes |
| | `app/auth/` | JWT authentication, role dependency, password hashing, and contract visibility predicate |
| | `app/schemas/` | Pydantic request/response models for auth, contracts, suppliers, workspace, and errors; request models reject unknown fields |
| | `app/models/` | SQLAlchemy ORM models for users, suppliers, contracts, approvals, versions, and audit events |
| | `app/database.py` | Async SQLAlchemy engine/session dependency and PostgreSQL schema checks |
| | `app/config.py` | Pydantic settings loaded from environment / project `.env`; validates schema, visibility mode, and token expiry |
| | `app/errors.py` | Shared API error response and exception handlers |
| | `app/services/` | Shared bucket calculations, reference generation, workspace query expressions, and local document storage |
| | `app/routers/` | Async route handlers for contract/supplier CRUD, workspace queries, approver assignment, document versions, and activity |
| | Storage adapter | Local PDF/DOCX storage with file validation, size limits, staging, and safe storage-key resolution |
| **Data** | PostgreSQL | Business records (§2) |
| | Local file store | Uploaded document bytes, addressed by `storage_key`; configure with `DOCUMENT_STORAGE_PATH` |
| **Tooling** | Swagger UI (`/docs`), ReDoc (`/redoc`) | Enabled for local/staging; disabled in production |
| | Alembic | Async migration environment, initial schema, and workspace API schema revision; future schema changes require migrations |
| | Ruff, `httpx`, unittest | Ruff lint/format, HTTPX ASGI test client, and backend foundation/feature tests |

### 1.3 Key interactions

The sequences below describe workflows implemented by the current backend. Authentication and health provide the entry points; workspace, contract, supplier, document version, approver, and activity endpoints use the async database session and shared authorization dependencies.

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
    participant FS as File store
    U->>FE: Click View source
    FE->>API: GET /contracts/{id}/versions
    API-->>FE: [v3 APPROVED, v2 SUPERSEDED, v1 SUPERSEDED]
    FE->>API: GET /contracts/{id}/versions/{v3}/file
    API->>DB: check contract visible, version belongs to contract
    API->>FS: open(storage_key)
    API->>DB: INSERT audit_events DOCUMENT_VIEWED
    API-->>FE: 200 application/pdf (inline)
```

**C. Data registration (Postman)** – supplier → contract → version → approvers. Each call runs: JWT → role check → validation → write + audit (see `06-Flows.md` F4).

### 1.4 Design principles

1. **One authorization layer.** UI calls and Postman calls go through the same security layer. Later, RAG and MCP will reuse it.
2. **Business rules live in one place.** The tile logic sits in `bucket_service` plus one SQL expression. The tile counts and the filtered list use the same query, so they always agree.
3. **Records and documents are kept apart.** Database rows hold the facts; the file store holds the bytes. The later RAG index will be a third store, never mixed into either.
4. **Reads are open, writes are restricted.** In MVP1 anyone can read any contract; only Procurement and Admin can write.
5. **Simple to run.** Everything runs locally: `uvicorn`, `vite` and Postgres in Docker. No deployment is needed.

### 1.5 Backend package layout

The tree below records the current backend layout. Feature route handlers and supporting services are implemented within the existing shared `routers/`, `schemas/`, `models/`, and `services/` packages; new features should continue to follow this organization unless a domain package split is justified by growth.

```
repository-root/
├── backend/
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       ├── 2026-11-29_1004_initial_schema.py
│   │       └── 2026-11-29_1028_workspace_api_tables.py
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── errors.py
│   │   ├── auth/                # tokens, passwords, dependencies, visibility
│   │   ├── models/              # users, suppliers, contracts, approvals, versions, audit
│   │   ├── routers/             # API composition, auth, health, contracts, suppliers, workspace
│   │   ├── schemas/             # auth, contracts, suppliers, workspace, errors
│   │   └── services/            # bucket, reference, workspace, document storage
│   └── tests/
│       ├── test_app_foundation.py
│       ├── test_document_versions.py
│       └── test_supplier_contract_api.py
├── SQL/                         # reference SQL definitions
├── docs/
├── .env.example
├── alembic.ini
├── pyproject.toml               # Ruff configuration
└── requirements.txt
```

The current implementation uses shared packages rather than isolated domain packages. If domain complexity grows, code can be reorganized by feature while keeping settings, database sessions, common errors, and base models as shared infrastructure:

```
backend/app/
├── auth/                        # shared authentication and authorization
├── contracts/                   # planned: router, schemas, service, repository, models
├── suppliers/                   # planned: router, schemas, service, repository, models
├── workspace/                   # planned: summary and bucket queries
├── versions/                    # planned: upload, metadata and storage integration
├── approvals/                   # planned: assignment and approval workflow
├── audit/                       # planned: append-only audit operations
├── config.py
├── database.py
├── errors.py
└── main.py
```

Feature modules should use explicit imports from other modules and should reuse shared database, authentication, and error-handling code rather than duplicating it.

---

## 2. Database Design

This section describes the logical data model. The initial Alembic revision establishes the base schema; the workspace API revision adds approval workflow fields, contract version history, and audit-event storage.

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
| contracts | contract_approvals | 1 → many | Approvers (Procurement, Legal, Finance, Security) |
| users | contract_approvals | 1 → many | A user approves many contracts; once per contract |
| users | contract_versions (uploaded_by) | 1 → many | Who uploaded each version |
| contracts / users | audit_events | 1 → many | Every change and document view, append-only |

### 2.3 Tables and key fields

**users**

| Field | Type | Key / rule |
|---|---|---|
| id | uuid | PK |
| email | varchar(254) | unique |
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
| start_date, expiry_date | date | CHECK expiry_date > start_date |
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
| file_name, mime_type | varchar | PDF or DOCX only |
| size_bytes | bigint | ≤ 20 MB |
| sha256 | char(64) | integrity |
| storage_key | varchar | path in the file store |
| uploaded_by | uuid | FK → users |
| uploaded_at | timestamptz | |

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
| action | enum | SUPPLIER_CREATED, CONTRACT_CREATED, CONTRACT_UPDATED, VERSION_UPLOADED, APPROVERS_ASSIGNED, DOCUMENT_VIEWED, … |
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

**Base:** `http://localhost:8000/api/v1` · JSON · `Authorization: Bearer <JWT>` on protected endpoints · full target spec in `openapi.yaml`. Interactive `/docs` and `/redoc` are available in local/staging environments and disabled in production.

The endpoints in the table below are implemented under `/api/v1` (with `/health` as the liveness endpoint). Protected endpoints require a bearer token; writes are restricted to Procurement and Admin where specified.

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
| 18 | PUT | `/contracts/{id}/approvers` | Replace approver list | Procurement, Admin | 200 |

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
{ "access_token": "eyJ…", "token_type": "bearer", "expires_in": 3600,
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

**POST /contracts/{id}/versions** (multipart/form-data: `file`, `version_status` = DRAFT | APPROVED)

```json
// 201
{ "id": "…", "version_no": 3, "version_status": "APPROVED", "file_name": "Apex_Support_Renewal_v3.pdf",
  "mime_type": "application/pdf", "size_bytes": 421888, "sha256": "9f2c…a71e",
  "uploaded_by": { "full_name": "Meera Iyer" }, "uploaded_at": "2026-11-12T09:14:00Z" }
// 415 UNSUPPORTED_FILE_TYPE · 413 FILE_TOO_LARGE · 422 EMPTY_FILE
```

**PUT /contracts/{id}/approvers**

```json
// request
{ "approvers": [
  { "approver_user_id": "…", "approver_role": "LEGAL",   "sequence": 1, "status": "PENDING", "due_date": "2026-12-10" },
  { "approver_user_id": "…", "approver_role": "FINANCE", "sequence": 2, "status": "PENDING" } ] }
// 200 → the saved list
// 422
{ "error": { "code": "SELF_APPROVAL_NOT_ALLOWED", "message": "The contract owner cannot be an approver." } }
```

### 3.3 Status codes used

`200` OK · `201` Created · `401` not signed in / expired · `403` role may not write · `404` not found · `409` duplicate · `413` file too large · `415` wrong file type · `422` validation / business rule · `503` storage unavailable

Full error-code list: `04-API-Spec.md` §3.

---

## 4. Out of this design (later MVPs)

- **RAG:** a document chunking + embedding pipeline and a pgvector table, reading from `contract_versions`.
- **MCP:** tools that call the same FastAPI services through the same security layer.
- **Review / renewal workflow (MVP2):** new endpoints on `contract_approvals` (approve / return) and a renewal decision record.
