# Northstar Contract Workspace (MVP1)

Contract visibility workspace and registration APIs built with **React + TypeScript (Vite)**, **FastAPI (Python)**, and **PostgreSQL** (schema `northstar`).

---

## Repository Structure

```text
nothstarsuppliermgmt/
├── .venv/                  # Python 3.13 virtual environment (pip)
├── northstar.config.json   # Unified service config for backend & frontend
├── package.json            # Root launcher scripts (npm start / npm run dev)
├── start-dev.mjs           # Starts both backend and frontend from northstar.config.json
├── backend/                # FastAPI API, SQLAlchemy ORM, Alembic migrations, seed & pytest
│   ├── alembic/            # Migrations targeting schema "northstar" (version_table_schema="northstar")
│   ├── app/
│   │   ├── auth/           # JWT (15-min expiry), bcrypt verification, RBAC dependencies
│   │   ├── db/             # Declarative Base (schema="northstar") and session management
│   │   ├── models/         # ORM models (users, suppliers, contracts, versions, files, approvals, audit)
│   │   ├── repositories/   # Shared visibility predicate (BR-7) and bucket/search queries
│   │   ├── routers/        # /api/v1 endpoints (auth, admin_users, workspace, suppliers, contracts, versions, approvers)
│   │   ├── schemas/        # Strict Pydantic v2 schemas (extra="forbid", ISO 3166-1 alpha-2 country & email validation)
│   │   ├── services/       # Business rules (BR-1..BR-12), audit logging, validation
│   │   └── storage/        # PostgresDocumentStorage (BYTEA storage in northstar.contract_version_files)
│   ├── tests/              # Pytest suite covering AC-1..AC-10 and AC-X.1..AC-X.2
│   ├── .env.example        # Environment variable template
│   ├── alembic.ini
│   ├── pyproject.toml      # Ruff & Pytest configuration
│   ├── requirements.txt
│   └── seed.py             # Idempotent seed script (8 users, 7 suppliers, 7 contracts, synthetic docs)
├── frontend/               # React + TypeScript + Vite + Tailwind CSS + TanStack React Query
│   ├── public/             # Northstar SVG favicon
│   ├── src/
│   │   ├── api/            # client.ts, auth.ts, contracts.ts, suppliers.ts, users.ts
│   │   ├── components/
│   │   │   ├── common/     # FieldError, PaginationBar, SearchBar, SearchableSelect, StatusTiles
│   │   │   ├── contracts/  # ActivityFeed, ApprovalsPanel, ContractDetail, ContractList,
│   │   │   │               # CreateContractWizard/ (WizardHeader, Step2VersionUpload, Step3ApproversReview), DocumentViewer
│   │   │   ├── layout/     # ProfileMenu, Sidebar
│   │   │   ├── suppliers/  # QuickSupplierModal, SuppliersView
│   │   │   └── users/      # UserModal, UsersView
│   │   ├── pages/          # LoginPage, WorkspacePage
│   │   ├── test/           # Vitest + Testing Library UI test suite (9 files, 41 tests)
│   │   └── utils/          # concurrency, countries, docxPreview, format, navigation, useDebouncedValue, validation
│   ├── eslint.config.js
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts      # Proxies /api -> http://127.0.0.1:8000
│   └── vitest.config.ts
├── postman/                # Northstar-MVP1.postman_collection.json (6 API test folders)
└── docs/                   # PRD, User Stories, Acceptance Criteria, API Spec, Data Model, Flows, Solution Design, OpenAPI, specs & design system
```

---

## Prerequisites

- **PostgreSQL 17** running in Docker on `localhost:5433` (database: `postgres`, admin user: `fde`)
- **Python 3.13+**
- **Node.js 22+** and **npm 10+**

---

## Quick Start (Backend + Frontend Together)

After completing the one-time backend DB migration/seed and `frontend` `npm install` below, start both servers together from the main folder (`d:\nothstarsuppliermgmt`):

```powershell
npm start
# or
npm run dev
```

This reads [northstar.config.json](northstar.config.json) via [start-dev.mjs](start-dev.mjs) and launches:
- **Backend (FastAPI / Uvicorn):** `http://127.0.0.1:8000` (Swagger UI at `/docs`)
- **Frontend (Vite / React):** `http://127.0.0.1:5173` (proxies `/api` → `http://127.0.0.1:8000`)

Press `Ctrl+C` to stop both processes cleanly. You can also run either individually via `npm run backend` or `npm run frontend`.

---

## Backend Setup & Commands (`backend/`)

### 1. Python Virtual Environment

From the repository root (`d:\nothstarsuppliermgmt`):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

### 2. Environment Configuration

Copy `backend/.env.example` to `backend/.env` and verify values:

- `ADMIN_DATABASE_URL`: PostgreSQL URL as `fde` (used by Alembic migrations and `seed.py`)
- `DATABASE_URL`: PostgreSQL URL as least-privilege `northstar_app` role (used by FastAPI at runtime; `INSERT`/`SELECT` only on `audit_events` and `contract_version_files`)
- `VISIBILITY_MODE`: `SCOPED` (MVP1 default) or `ALL`. Under `SCOPED`, users see contracts they own, approve, or hold the next action on; `PROCUREMENT` sees all non-confidential contracts; `ADMIN` can read all contracts including confidential ones.
- `JWT_EXPIRE_MINUTES`: `15` (`900` seconds)
- `BUSINESS_TIMEZONE`: `Europe/Luxembourg`

### 3. Database Migrations (`northstar` schema)

```powershell
cd backend
..\.venv\Scripts\alembic.exe upgrade head
```

This creates:
- Schema `northstar`, extension `pg_trgm` (inside `northstar`), enums, and sequences (`supplier_code_seq`, `contract_ref_seq`)
- Tables: `users`, `suppliers`, `contracts` (generated `notice_deadline`; fixed `category` enum and optional https `source_reference` from migration `0007`), `contract_versions`, `contract_version_files` (`BYTEA`), `contract_approvals`, `audit_events` (append-only trigger + role grants), and `alembic_version`

### 4. Seed Demo Data

```powershell
cd backend
..\.venv\Scripts\python.exe seed.py
```

Seeds `8` users (`Northstar#2026`), `7` suppliers (`SUP-0001`–`SUP-0007`), `7` contracts (`NS-2026-0001`–`NS-2026-0007`, including confidential `C7`), `12` approvals, `9` synthetic PDF/DOCX versions in `northstar.contract_version_files`, and initial `audit_events`.

### 5. Run API Server & Swagger UI

```powershell
cd backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health Check:** `http://127.0.0.1:8000/health`

**API Endpoints (`/api/v1`):**
- **Auth:** `POST /auth/login`, `GET /auth/me`, `GET /users`
- **Admin Users (`ADMIN` only):** `GET /admin/users`, `POST /admin/users`, `GET /admin/users/{id}`, `PATCH /admin/users/{id}`
- **Workspace:** `GET /workspace/summary`
- **Suppliers:** `GET /suppliers`, `POST /suppliers`, `GET /suppliers/{id}`, `PATCH /suppliers/{id}`
- **Contracts:** `GET /contracts`, `POST /contracts`, `GET /contracts/{id}`, `PATCH /contracts/{id}`, `GET /contracts/{id}/activity`
- **Versions:** `GET /contracts/{id}/versions`, `POST /contracts/{id}/versions`, `GET /contracts/{id}/versions/{vid}/file`
- **Approvers:** `GET /contracts/{id}/approvers`, `PUT /contracts/{id}/approvers`, `POST /contracts/{id}/approvers/decision`

### 6. Lint & Run Tests

```powershell
cd backend
..\.venv\Scripts\ruff.exe check app tests seed.py alembic/versions
..\.venv\Scripts\python.exe -m pytest -v
```

---

## Frontend Setup & Commands (`frontend/`)

### 1. Install Dependencies

```powershell
cd frontend
npm install
```

Installed libraries: `react`, `react-dom`, `@tanstack/react-query`, `lucide-react`, `mammoth`, `tailwindcss`, `@tailwindcss/vite`, `vite`, `@vitejs/plugin-react`, `typescript`, `eslint`, `vitest`, `@testing-library/react`.

### 2. Run Dev Server, Lint, Tests, Typecheck & Build

```powershell
cd frontend
npm run dev        # Starts Vite on http://127.0.0.1:5173 (proxies /api -> http://127.0.0.1:8000)
npm run lint       # Runs ESLint (TypeScript, React Hooks, jsx-a11y)
npm test           # Runs Vitest + React Testing Library UI tests
npm run typecheck  # Runs tsc --noEmit
npm run build      # Runs tsc -b && vite build
```

---

## Postman Collection (`postman/`)

Import [postman/Northstar-MVP1.postman_collection.json](postman/Northstar-MVP1.postman_collection.json) into Postman to run automated API checks across all 6 folders:

1. **Auth** (seed user logins, `401` invalid password, `401` missing token)
2. **Suppliers** (`201` create, `409 SUPPLIER_DUPLICATE`, `422 VALIDATION_ERROR`, `403 FORBIDDEN` for Legal, deactivate/activate)
3. **Contracts** (`201` create, `422 INVALID_DATE_RANGE`, `422 NOTICE_BEFORE_START`, `422 READ_ONLY_FIELD`, `403 FORBIDDEN` for Finance)
4. **Versions** (multipart PDF/DOCX upload & version history)
5. **Approvers** (`200` replace approvers, `422 SELF_APPROVAL_NOT_ALLOWED`, `422 DUPLICATE_APPROVER`, `403 FORBIDDEN` for Business Owner)
6. **Workspace** (summary counts, bucket filters, search, visibility check)

---

## End-to-End Demo Walkthrough (MVP1)

1. **Start both servers:** Run `npm start` from the root folder (`http://127.0.0.1:5173/` frontend, `http://127.0.0.1:8000/docs` Swagger UI).
2. **Sign in (`S1`):** Open `http://127.0.0.1:5173/` and sign in with `meera.iyer@northstar.test` / `Northstar#2026` (`PROCUREMENT`).
3. **Inspect Workspace (`S2`):** Confirm top tiles show **Due soon `3`**, **Awaiting me `2`**, **At risk `1`**, with `6` non-confidential contracts (`C1`–`C6`) sorted by nearest `notice_deadline` (`Orbit Logistics` first, expired `Helix Print` last; confidential `C7` is visible to Kavya, Nina, and Admin).
4. **Filter & Search (`S3`):** Click **At risk** (shows `Orbit Logistics – Courier SLA`), click again to clear, and type `apex` or `licence` in the search bar (`≥ 2` chars).
5. **Inspect Detail & View Source (`S4`):** Select `Apex IT Services – Support Renewal`, review owner, `notice_deadline`, `next_action`, approvals, and recent activity, then click **View source** to open `v3 · Approved version` inline and switch to `v1` to verify the `"Superseded – not the current version"` banner (and new `Document viewed` audit event).
6. **Contract Creation & Suppliers (Procurement/Admin):** Use the collapsible left sidebar to open **Suppliers** (create/edit with searchable 249-country ISO 3166-1 alpha-2 dropdown & mandatory/ISO code validation, deactivate/activate) or **Contract Creation** (3-step wizard: Contract Details → Document Upload → Assign Approvers excluding owner per BR-11) and verify the new contract opens directly in **Workspace**.
7. **Maintain an existing contract (Procurement/Admin):** In the detail panel use **Edit** (only changed fields are saved with `If-Match`; on an approved contract dates and commercial terms are locked with `422 AMENDMENT_REQUIRED`; changing dates while in review asks to confirm that completed reviews reset; only Admin can untick **Confidential**), **Upload new version** (warns before resetting completed reviews; hidden on signed/active/terminated contracts) and **Manage approvers** in the Approvals panel (decided approvers are locked, the owner is never offered).
8. **Resume, duplicate warning and ERP lookup (Procurement/Admin):** Start a contract in **Contract Creation** and leave after step 1 – the list shows **Setup incomplete** and the detail panel offers **Continue setup**, which reopens the wizard at the missing step (step 2 → 1 **Back** updates the same contract, never creates a second one). Choose *Apex IT Services* with type *Services* to see the **Possible duplicate** warning (acknowledgement is recorded in the audit). In **Suppliers → Register new supplier** use **Look up in ERP (simulated)** to fill the form from the mock ERP master; suppliers saved without an ERP reference show **Unverified**. Set `ERP_MOCK_FAIL=true` in `backend/.env` to demo the ERP outage and Retry.
9. **User Management (`ADMIN` only):** Sign in with `admin@northstar.test` / `Northstar#2026`, open the **Users** sidebar tab, and verify user search, role/status filters, creating a new user, editing profile/role/password, and activating/deactivating accounts (with self-deactivation and self-demotion guardrails).
10. **Verify Tests:**
   - Backend: `..\.venv\Scripts\python.exe -m pytest -v` inside `backend/` (`63` test functions, some parametrised)
   - Frontend: `npm test` inside `frontend/` (`78` tests across `12` files)

---

## Documentation

- [01-PRD.md](docs/01-PRD.md) — Business rules (`BR-1`–`BR-12`) and functional requirements
- [02-User-Stories.md](docs/02-User-Stories.md) — User stories (`US-1`–`US-10`)
- [03-Acceptance-Criteria.md](docs/03-Acceptance-Criteria.md) — Acceptance criteria (`AC-*`)
- [04-API-Spec.md](docs/04-API-Spec.md) & [openapi.yaml](docs/openapi.yaml) — Endpoint contracts and error codes (`openapi.yaml` is generated from the code: `cd backend` → `..\.venv\Scripts\python.exe scripts\export_openapi.py`; never edit it by hand)
- [05-Data-Model.md](docs/05-Data-Model.md) — PostgreSQL schema and seed baseline
- [06-Flows.md](docs/06-Flows.md) — System and user flows
- [07-Screen-Designs.md](docs/07-Screen-Designs.md) — Screen designs (`S1`–`S5`)
- [08-Solution-Design.md](docs/08-Solution-Design.md) — Architecture and solution design
- [MASTER.md](design-system/northstar/MASTER.md) — UI/UX design system tokens, typography, and component specs (`pages/` for [workspace.md](design-system/northstar/pages/workspace.md) & [login.md](design-system/northstar/pages/login.md))
