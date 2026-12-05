# Solution Design – Northstar Contract Workspace (MVP1)

**MVP user story:** As a user (Procurement / Legal / Finance), I want to see all my contracts grouped by Due soon,
Awaiting me and At risk, with details such as owner, deadlines and next action, so that I can act before notice
deadlines are missed.

**Scope:** React → FastAPI → PostgreSQL, with contract maintenance (edit, versions, approvers), confidential
contracts and a simulated ERP supplier master. RAG, MCP and the renewal workflow come later; the design leaves a
clean place for them (§4).

Where the details live: business rules in [01-PRD.md](01-PRD.md), decisions in [adr/](adr/), endpoints and error codes
in [04-API-Spec.md](04-API-Spec.md) and [openapi.yaml](openapi.yaml), tables in [05-Data-Model.md](05-Data-Model.md),
flows in [06-Flows.md](06-Flows.md), screens in [07-Screen-Designs.md](07-Screen-Designs.md).

---

## 1. Architecture

### 1.1 Architecture diagram

```mermaid
flowchart LR
    subgraph CLIENT["Browser – React + TypeScript (Vite, Tailwind, TanStack Query)"]
        direction TB
        P1["LoginPage"]
        P2["WorkspacePage<br/>Sidebar · StatusTiles · SearchBar · ContractList<br/>ContractDetail · ApprovalsPanel · ActivityFeed · DocumentViewer"]
        P3["Maintenance dialogs (ModalShell)<br/>EditContractModal · UploadVersionModal · ManageApproversModal"]
        P4["CreateContractWizard · SuppliersView · QuickSupplierModal<br/>ErpLookupPanel · UsersView / UserModal (ADMIN)"]
        AC["src/api/* – apiFetch<br/>JWT · withRequestConcurrency (If-Match, Idempotency-Key)"]
        P1 --> AC
        P2 --> AC
        P3 --> AC
        P4 --> AC
    end
    PM["Postman / Newman · Swagger UI"]
    subgraph API["FastAPI – Python 3.13 (backend/app/&lt;domain&gt;/)"]
        direction TB
        R["Routers<br/>auth · users · workspace · suppliers · erp<br/>contracts · versions · approvers"]
        SEC["Security dependencies<br/>get_current_user · require_role<br/>valid_visible_contract · visibility_predicate"]
        SVC["Services<br/>contracts/service · version_service · approver_service · reviews<br/>suppliers/service · users/service · core/audit · core/concurrency"]
        REPO["Repositories (SQLAlchemy async)<br/>contracts/repository · buckets"]
        STO["Storage adapter<br/>core/storage – PostgreSQL BYTEA"]
        ERPA["ErpSupplierAdapter<br/>MockErpAdapter (suppliers/erp.py)"]
        R --> SEC --> SVC
        SVC --> REPO
        SVC --> STO
        SVC --> ERPA
    end
    DB[("PostgreSQL – schema northstar<br/>users · suppliers · contracts · contract_versions<br/>contract_version_files · contract_approvals<br/>audit_events · idempotency_keys")]
    JSON[["backend/data/erp_suppliers.json<br/>(simulated ERP master)"]]
    AC -- "JSON /api/v1" --> R
    PM -- "JSON + multipart" --> R
    REPO --> DB
    STO --> DB
    ERPA --> JSON
```

### 1.2 Key components

| Layer | Component | Responsibility |
|---|---|---|
| **Frontend** | `pages/LoginPage` | Email/password sign-in with inline email check; JWT in `sessionStorage`, session restored via `/auth/me` |
| | `pages/WorkspacePage`, `layout/Sidebar`, `layout/ProfileMenu` | Navigation shell (`Workspace`, `Contract Creation`, `Suppliers`, `Email log`, ADMIN-only `Users`); `canWrite` (Procurement/Admin), `isAdmin` |
| | `pages/DashboardPage`, `dashboard/KpiCard`, `dashboard/NeedsActionTable` | CC-12 Portfolio overview (`/overview`, first sidebar item): 6 KPI cards and top-8 Needs action from `GET /dashboard/summary`; cards call `WorkspacePage.handleOpenWorkspace({ bucket?, filters? })`, rows open `/contracts/:id`; Notice ≤ 90 days is display-only ([ADR-0019](adr/0019-portfolio-overview-dashboard.md)) |
| | `common/StatusTiles`, `common/SearchBar`, `contracts/ContractList` | Tiles with click-to-filter; search ≥ 2 chars (debounced); paged list with bucket, Confidential and Setup incomplete badges |
| | `contracts/ContractDetail` | Owner, dates, status, next action; **Edit**, **Upload new version**, **Continue setup**, **View source**; greyed-out Review contract; legacy SharePoint link (reference only) |
| | `contracts/ApprovalsPanel`, `contracts/ActivityFeed` | Approvals in sequence with **Manage approvers**; last 10 audit events |
| | `contracts/DocumentViewer` | PDF inline, DOCX preview (`mammoth` + sanitizing) and download, version selector, Superseded banner |
| | `common/ModalShell` | Shared accessible dialog: `role="dialog"`, `aria-modal`, labelled title, focus trap, Escape closes, focus returns to the trigger |
| | `contracts/EditContractModal` | Changed-fields-only PATCH; locked fields after approval; Admin-only untick of Confidential; review-reset confirmation; stale-version Reload ([F7](06-Flows.md#f7-edit-contract--review-reset-and-amendment_required)) |
| | `contracts/UploadVersionModal` | New draft version with reset warning; same file checks as the wizard (PDF/DOCX, not empty, ≤ 20 MB) |
| | `contracts/ManageApproversModal` | Diff-update approvers; decided rows locked ("Decision recorded – cannot be removed"); owner never offered |
| | `contracts/CreateContractWizard/` | 3 steps (details, document, approvers) with Back, resume at the missing step, duplicate banner ([F8](06-Flows.md#f8-resume-an-unfinished-contract-and-back), [F9](06-Flows.md#f9-duplicate-check-visibility-safe)) |
| | `suppliers/SuppliersView`, `suppliers/QuickSupplierModal`, `suppliers/ErpLookupPanel` | Supplier directory with Unverified badge; create/edit/deactivate; "Look up in ERP (simulated)" with Retry ([F10](06-Flows.md#f10-erp-supplier-lookup-incl-outage)) |
| | `users/UsersView`, `users/UserModal` | ADMIN-only user search, filters, create/edit/password reset, self-lockout protection |
| | `layout/NotificationBell`, `pages/EmailLogPage` | Header bell with unread badge, list, open contract, Mark as read (`If-Match`) / Mark all as read, 60 s polling; Simulated Email Log table with Run reminders for Procurement/Admin ([F12](06-Flows.md#f12-notifications-reminders-and-escalation-cc-03)) |
| | `api/*`, `utils/*` | `apiFetch` (JWT, 401 redirect, error parsing), `withRequestConcurrency`, `useStableIdempotencyKey`, `isStaleVersionError`, countries, DOCX preview, validation |
| **Backend** | Routers (`*/router.py`, `contracts/versions_router.py`, `contracts/approvers_router.py`, `suppliers/erp_router.py`) | HTTP only: Pydantic validation (`StrictSchema`, `extra="forbid"`), call a service, shape the response, `ETag` |
| | `auth/dependencies.py`, `contracts/dependencies.py` | `get_current_user` (JWT, active user), `require_role(...)`, `valid_visible_contract` (404 + `PERMISSION_DENIED` audit) |
| | `contracts/repository.py` | `visibility_predicate`, list/summary/search queries, `find_possible_duplicates`, `sql_setup_incomplete_expr`; CC-12 aggregates `get_dashboard_counts`, `get_live_value_by_currency`, `list_needs_action` (all filtered by `visibility_predicate`) |
| | `dashboard/` (router, service, schemas) | CC-12 `GET /dashboard/summary`: `get_dashboard_summary` reuses `get_workspace_summary` for At risk / Awaiting me (numbers equal the tiles) plus the aggregates above; read-only, no audit (D6) |
| | `contracts/buckets.py` | BR-1 to BR-6, BR-12 as SQL expressions; `business_today()` in Europe/Luxembourg |
| | `contracts/service.py` | Create/update contracts; edit rules A/B ([ADR-0002](adr/0002-edit-rules-after-approval.md), [ADR-0004](adr/0004-confidential-unset-admin-only.md)); status transition guards |
| | `contracts/reviews.py` | Shared review reset: `DONE`/`RETURNED` → `PENDING`, `APPROVED` → `IN_REVIEW` on new draft |
| | `contracts/version_service.py` | Type/size checks, SHA-256, version numbering, signed copy rules, supersede previous approved version |
| | `contracts/approver_service.py` | Approver diff-update, decided-approver lock, decisions, promotion to `APPROVED` |
| | `suppliers/service.py`, `suppliers/erp.py` | Supplier rules; ERP adapter protocol, `MockErpAdapter`, `validate_against_erp` ([ADR-0006](adr/0006-erp-optional-simulated-master.md)) |
| | `users/service.py` | Admin user management, case-insensitive email uniqueness, self-lockout guards |
| | `notifications/` (router, service, repository, models, schemas) | In-app notifications + simulated `email_log` behind one `notify()` call, deduplicated by `(recipient, dedupe_key)`; approval event hooks (called from `approver_service`); `run_reminders` (90/60/30 + Monday escalation); visibility-scoped reads ([ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md)) |
| | `core/audit.py` | Append-only audit events incl. `record_permission_denied` |
| | `core/concurrency.py` | `check_expected_version`, `parse_if_match`, `run_idempotent`, `IdempotencyKey` model ([ADR-0008](adr/0008-optimistic-locking-and-idempotency.md)) |
| | `core/storage.py` | Document storage adapter (PostgreSQL `BYTEA` now, object storage later) |
| | `core/exceptions.py` | `AppError` (optional response headers) and the single error envelope; unhandled errors logged with the request ID (CC-14) |
| | `core/startup.py`, `core/config.py` | CC-14: `APP_ENV`, `CORS_ORIGINS`, `LOG_*` settings; `validate_runtime_settings` refuses short/placeholder secrets and a production `*` origin ([ADR-0020](adr/0020-operational-hardening.md)) |
| | `core/observability.py`, `core/security_headers.py`, `core/health.py` | CC-14: `RequestIdMiddleware` (`X-Request-ID`), text/JSON logging with request id, security headers (CSP, nosniff, frame, referrer, HSTS in production), `/health` + `/health/ready` |
| | `core/rate_limit.py`, `auth/login_guard.py`, `knowledge/quota.py` | CC-14: in-memory sliding-window `RateLimiter`; sign-in 5/min per email and IP with the `app.security` log; per-user LLM budget (10/min, 200/business day) on `/assistant/turn` + `/rag/query` |
| | `jobs/` (config, daily, scheduler) | CC-14: daily job (reminders + expired idempotency-key purge) under a Postgres advisory lock; in-process scheduler from the app lifespan (`SCHEDULER_ENABLED`), catch-up on start; CLI `python -m app.jobs.daily` |
| **Data** | PostgreSQL | Business records and document bytes in schema `northstar` ([05](05-Data-Model.md)) |
| **Tooling** | Swagger UI (`/docs`), Postman/Newman, Alembic, `seed.py`, `scripts/export_openapi.py` | API inspection and regression; migrations; demo data; generated `docs/openapi.yaml` |
| **Delivery** (CC-14) | `.github/workflows/ci.yml`, `.gitleaks.toml`, `.pre-commit-config.yaml`, `backend/Dockerfile`, `frontend/Dockerfile` + `nginx.conf`, `docker-compose.yml` | CI (ruff, clean-DB migrate + seed + pytest, OpenAPI drift, typecheck, lint, vitest, build, gitleaks over full history); containers: pgvector db, one-shot migrate, api (scheduler on), nginx web serving the SPA with its CSP and proxying the API same-origin ([11](11-Environment-and-Runbook.md)) |
| **Design system** | `design-system/northstar/MASTER.md` + `pages/*.md` | Tokens (`var(--color-*)`), typography, component rules; page rules override MASTER (ui-ux-pro-max) |

### 1.3 Key interactions

**A. Workspace load (the MVP story)**

```mermaid
sequenceDiagram
    actor U as User (Meera)
    participant FE as React
    participant API as FastAPI
    participant SEC as Security deps
    participant DB as PostgreSQL
    U->>FE: Sign in
    FE->>API: POST /auth/login
    API-->>FE: 200 JWT + user
    par tiles
        FE->>API: GET /workspace/summary
        API->>SEC: verify JWT, build visibility_predicate
        SEC->>DB: one query: bucket CASE + awaiting_me EXISTS (today = 28 Nov 2026)
        DB-->>FE: {due_soon:3, awaiting_me:2, at_risk:1}
    and list
        FE->>API: GET /contracts?page=1&size=25
        API->>DB: same predicate + bucket, ordered by notice_deadline
        API-->>FE: {items:[…], total:6}
    end
    U->>FE: Click At risk / type "orbit"
    FE->>API: GET /contracts?bucket=AT_RISK&q=orbit
    API-->>FE: {items:[C2]}
    U->>FE: Select contract
    FE->>API: GET /contracts/{id} + GET /contracts/{id}/activity
    API-->>FE: detail + approvals + current version + setup_incomplete + events
```

**B. View source**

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
    API->>DB: contract visible? version belongs to contract?
    API->>DB: SELECT content FROM northstar.contract_version_files
    API->>DB: INSERT audit_events DOCUMENT_VIEWED
    API-->>FE: 200 application/pdf (inline)
```

**C. Maintenance write (edit, upload, approvers)**

```mermaid
sequenceDiagram
    actor P as Procurement
    participant FE as Dialog (ModalShell)
    participant API as FastAPI
    participant DB as PostgreSQL
    P->>FE: Save
    FE->>API: PATCH/POST/PUT …  If-Match: "n"  Idempotency-Key: k
    API->>API: role check · valid_visible_contract · check_expected_version
    API->>API: business rules (edit rules, file checks, approver locks)
    API->>DB: write · version n+1 · reset reviews if needed · audit event
    API->>DB: store response under key k (24 h)
    API-->>FE: 200/201  ETag: "n+1"
    FE->>FE: invalidate detail, list, summary, activity queries
```

Other flows (registration, edit, resume, duplicate check, ERP, confidential access) are in [06-Flows.md](06-Flows.md).

### 1.4 Design principles

1. **One authorization layer.** UI, Postman and – later – RAG and MCP calls go through the same dependencies and
   the same `visibility_predicate` ([ADR-0001](adr/0001-visibility-scoped-and-confidential.md)).
2. **Business rules live in one place.** Tile logic is one SQL expression used by counts and lists, so they always
   agree. Edit rules are constants in one service; the review reset is one shared function.
3. **Records and documents are kept apart.** Metadata in `contract_versions`; bytes in `contract_version_files`
   behind the storage adapter. A RAG index will be a third store.
4. **Least visibility, restricted writes.** `SCOPED` by default, confidential contracts restricted in every mode;
   only Procurement and Admin write; denials are audited.
5. **No lost updates, no double writes.** `If-Match` on updates, `Idempotency-Key` on creates
   ([ADR-0008](adr/0008-optimistic-locking-and-idempotency.md)).
6. **Integrations behind adapters.** ERP is a protocol with a mock implementation; storage is an adapter.
7. **Simple to run.** Everything runs locally (`npm start` at the root starts backend and frontend). No deployment.

### 1.5 Repository layout

```
nothstarsuppliermgmt/
├── CLAUDE.md                     # rules for Claude Code and teammates
├── CHANGELOG.md
├── .claude/skills/               # 13 committed agent skills (skills-lock.json)
├── design-system/northstar/      # MASTER.md + pages/*.md (ui-ux-pro-max)
├── backend/
│   ├── app/
│   │   ├── main.py               # app factory, CORS, middleware, lifespan (scheduler), routers, error handlers
│   │   ├── auth/                 # config (VISIBILITY_MODE, JWT), security, dependencies, router
│   │   ├── contracts/            # router, versions_router, service, version_service,
│   │   │                         # reviews, repository, buckets, models, schemas
│   │   ├── reviews/              # unified ReviewCycle package: config, router, service, repository, dependencies, models, schemas
│   │   ├── suppliers/            # router, erp_router, service, erp (mock adapter), countries, models, schemas
│   │   ├── users/                # admin users router, service, models
│   │   ├── notifications/        # router (+ email-log), service (notify, reminders & escalations), repository, models, schemas
│   │   ├── workspace/            # summary router
│   │   ├── dashboard/            # CC-12 Portfolio overview: router, service, schemas (read-only)
│   │   ├── jobs/                 # CC-14 daily job + in-process scheduler
│   │   └── core/                 # audit, concurrency, config, database, enums, exceptions, health, observability,
│   │                             # rate_limit, schemas, security_headers, startup, storage
│   ├── alembic/versions/         # 0001 … 0013 (0013 unifies contract_approvals & renewals into review_cycles)
│   ├── data/erp_suppliers.json   # simulated ERP supplier master
│   ├── scripts/export_openapi.py # writes docs/openapi.yaml
│   ├── seed.py                   # demo data (today = 28 Nov 2026)
│   └── tests/                    # pytest (async client, frozen clock)
├── frontend/src/
│   ├── api/                      # client.ts (apiFetch, withRequestConcurrency), auth, contracts, notifications, reviews, suppliers, users
│   ├── components/
│   │   ├── common/               # FieldError, ModalShell, PaginationBar, SearchBar, SearchableSelect, StatusTiles
│   │   ├── contracts/            # ActivityFeed, AssignStepsModal, ContractDetail, ContractList, DelegateStepModal,
│   │   │                         # DocumentViewer, EditContractModal, OpenCycleModal, RecordNoticeModal,
│   │   │                         # RenewalOutcomeModal, ResubmitCycleModal, ReviewCyclePanel, ReviewPanelModal,
│   │   │                         # UploadVersionModal, CreateContractWizard/
│   │   ├── dashboard/            # KpiCard, NeedsActionTable (CC-12)
│   │   ├── layout/               # NotificationBell, ProfileMenu, Sidebar
│   │   ├── suppliers/            # ErpLookupPanel, QuickSupplierModal, SuppliersView
│   │   └── users/                # UserModal, UsersView
│   ├── pages/                    # DashboardPage, EmailLogPage, LoginPage, WorkspacePage, …
│   ├── utils/                    # concurrency, countries, docxPreview, format, navigation, useDebouncedValue, validation
│   └── test/                     # Vitest + Testing Library
├── postman/                      # Northstar-MVP1.postman_collection.json
└── docs/                         # this documentation set (index: docs/README.md)
```

---

## 2. Database design

Tables, columns, constraints, the Mermaid ER diagram and the seed data are in [05-Data-Model.md](05-Data-Model.md).
In short: ten tables in schema `northstar` (incl. `notifications` and the append-only `email_log`, CC-03); versions and approvals hang off contracts; document bytes are separate;
audit events are append-only (trigger + grants); `idempotency_keys` stores replayable responses.

**Why there is no DELETE:** nothing in the audit trail may disappear (Q60, Q61). Suppliers and users are deactivated;
versions are immutable (BR-10); an approver is removed by `PUT`-ing the list without them (decided approvers cannot be
removed).

**Why PATCH and not PUT for suppliers and contracts:** a partial update cannot clear a field the caller did not send.
PUT is used where full replacement is the intent: the approver list.

## 3. API design

Endpoints, roles, headers, error codes and examples: [04-API-Spec.md](04-API-Spec.md). Schemas: [openapi.yaml](openapi.yaml)
(generated). Conventions: ISO dates, UUID IDs with generated read-only references (`NS-2026-0001`, `SUP-0001`), paged
lists `{items, page, size, total}`, one error envelope, `ETag` on every entity response.

## 4. Out of this design (later)

- **RAG:** chunking + embedding of authorized versions into pgvector, filtered by `visibility_predicate`, answers with
  file, clause and version (Q66–Q69).
- **MCP:** tools such as `list_due_renewals`, `get_contract`, `create_review_task` calling the same services through
  the same dependencies; a person confirms sensitive actions (Week 8 brief slide 7, Q72, Q73).
- **Real ERP adapter** replacing `MockErpAdapter` (OD-5).
- **Real email / Teams delivery and a scheduler** behind the `notifications` service boundary (V2 of CC-03).

*(CC-06 / ADR-0012 replaced CC-04 `backend/app/renewals/` and legacy `contract_approvals` with the unified `backend/app/reviews/` domain, `ReviewCyclePanel`, `ReviewPanelModal`, and supporting cycle modals.)*

See [10-Real-Simulated-Backlog.md](10-Real-Simulated-Backlog.md) for the full list.


---

## CC-08 Documents & Extraction Package (`backend/app/documents/`)

- `models.py`: `Document`, `DocumentVersion`, `DocumentFile`, `DocumentText`.
- `repository.py`: SQL visibility (`document_visibility_predicate` reusing `visibility_predicate` for contracts, M3 for `FINANCIAL_STATEMENT`, M1 for library), duplicate SHA-256 lookup, keyword search over `document_texts`.
- `service.py` / `router.py`: CRUD, versioning with `If-Match` / `Idempotency-Key`, archive with reason, file streaming (`DOCUMENT_VIEWED` audit), and `/documents/search` (`DOCUMENT_SEARCHED` audit without raw query text).
- `extraction.py` + `scripts/extract_all.py`: `Extractor` protocol (`DefaultExtractor` via `pypdf` and `python-docx`), background extraction hook on both contract and document uploads, idempotent backfill script.
