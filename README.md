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
│   │   ├── routers/        # /api/v1 endpoints (auth, workspace, suppliers, contracts, versions, approvers)
│   │   ├── schemas/        # Strict Pydantic v2 schemas (extra="forbid")
│   │   ├── services/       # Business rules (BR-1..BR-12), audit logging, validation
│   │   └── storage/        # PostgresDocumentStorage (BYTEA storage in northstar.contract_version_files)
│   ├── tests/              # Pytest suite covering AC-1..AC-10 and AC-X.1..AC-X.2
│   ├── .env.example        # Environment variable template
│   ├── alembic.ini
│   ├── pyproject.toml      # Ruff & Pytest configuration
│   ├── requirements.txt
│   └── seed.py             # Idempotent seed script (8 users, 6 suppliers, 6 contracts, synthetic docs)
├── frontend/               # React + TypeScript + Vite + Tailwind CSS + TanStack React Query (scaffolded)
│   ├── src/
│   │   ├── api/            # client.ts, auth.ts, contracts.ts
│   │   ├── components/     # StatusTiles, SearchBar, ContractList, ContractDetail, ApprovalsPanel, ActivityFeed, DocumentViewer
│   │   └── pages/          # LoginPage, WorkspacePage
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts      # Proxies /api -> http://127.0.0.1:8000
└── docs/                   # PRD, User Stories, Acceptance Criteria, API Spec, Data Model, Flows, Solution Design, OpenAPI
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
- `VISIBILITY_MODE`: `ALL` (MVP1 default) or `SCOPED`
- `JWT_EXPIRE_MINUTES`: `15` (`900` seconds)
- `BUSINESS_TIMEZONE`: `Europe/Luxembourg`

### 3. Database Migrations (`northstar` schema)

```powershell
cd backend
..\.venv\Scripts\alembic.exe upgrade head
```

This creates:
- Schema `northstar`, extension `pg_trgm` (inside `northstar`), enums, and sequences (`supplier_code_seq`, `contract_ref_seq`)
- Tables: `users`, `suppliers`, `contracts` (generated `notice_deadline`), `contract_versions`, `contract_version_files` (`BYTEA`), `contract_approvals`, `audit_events` (append-only trigger + role grants), and `alembic_version`

### 4. Seed Demo Data

```powershell
cd backend
..\.venv\Scripts\python.exe seed.py
```

Seeds `8` users (`Northstar#2026`), `6` suppliers (`SUP-0001`–`SUP-0006`), `6` contracts (`NS-2026-0001`–`NS-2026-0006`), `11` approvals, `8` synthetic PDF/DOCX versions in `northstar.contract_version_files`, and initial `audit_events`.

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
- **Workspace:** `GET /workspace/summary`
- **Suppliers:** `GET /suppliers`, `POST /suppliers`, `GET /suppliers/{id}`, `PATCH /suppliers/{id}`
- **Contracts:** `GET /contracts`, `POST /contracts`, `GET /contracts/{id}`, `PATCH /contracts/{id}`, `GET /contracts/{id}/activity`
- **Versions:** `GET /contracts/{id}/versions`, `POST /contracts/{id}/versions`, `GET /contracts/{id}/versions/{vid}/file`
- **Approvers:** `GET /contracts/{id}/approvers`, `PUT /contracts/{id}/approvers`

### 6. Lint & Run Tests

```powershell
cd backend
..\.venv\Scripts\ruff.exe check app tests seed.py alembic/versions
..\.venv\Scripts\python.exe -m pytest -v
```

---

## Frontend Setup & Commands (`frontend/`)

> **Status:** Folder structure, dependencies, and Vite proxy configuration are in place; UI pages and components are ready to be implemented.

### 1. Install Dependencies

```powershell
cd frontend
npm install
```

Installed libraries: `react`, `react-dom`, `@tanstack/react-query`, `lucide-react`, `tailwindcss`, `@tailwindcss/vite`, `vite`, `@vitejs/plugin-react`, `typescript`.

### 2. Run Dev Server, Typecheck & Build

```powershell
cd frontend
npm run dev        # Starts Vite on http://localhost:5173 (proxies /api -> http://127.0.0.1:8000)
npm run lint       # Runs ESLint (TypeScript, React Hooks, jsx-a11y)
npm run typecheck  # Runs tsc --noEmit
npm run build      # Runs tsc -b && vite build
```

---

## Documentation

- [01-PRD.md](docs/01-PRD.md) — Business rules (`BR-1`–`BR-12`) and functional requirements
- [02-User-Stories.md](docs/02-User-Stories.md) — User stories (`US-1`–`US-10`)
- [03-Acceptance-Criteria.md](docs/03-Acceptance-Criteria.md) — Acceptance criteria (`AC-*`)
- [04-API-Spec.md](docs/04-API-Spec.md) & [openapi.yaml](docs/openapi.yaml) — Endpoint contracts and error codes
- [05-Data-Model.md](docs/05-Data-Model.md) — PostgreSQL schema and seed baseline
- [06-Flows.md](docs/06-Flows.md) — System and user flows
- [07-Screen-Designs.md](docs/07-Screen-Designs.md) — Screen designs (`S1`–`S5`)
- [08-Solution-Design.md](docs/08-Solution-Design.md) — Architecture and solution design
