# Northstar Contract Workspace

Post-signature supplier contract control for Northstar (Testleaf FDE Week 8): see who owns each contract, what happens next, when notice is due and which version is approved; run approval, amendment and renewal through one controlled review cycle; manage suppliers (lifecycle, risk, Supplier 360) and documents; ask clause questions with citations through RAG, an MCP server or the Northstar Assistant. AI never approves, signs or renews. Built with **React + TypeScript (Vite)**, **FastAPI (Python)** and **PostgreSQL** with pgvector (schema `northstar`); runs locally or with `docker compose up --build`.

- **Scope in one page:** [docs/01-PRD.md](docs/01-PRD.md) · **change specs:** [docs/specs/README.md](docs/specs/README.md)

- **Start here for the documents:** [docs/README.md](docs/README.md) (index, owners, which doc to update when)
- **What is real, simulated or backlog:** [docs/10-Real-Simulated-Backlog.md](docs/10-Real-Simulated-Backlog.md)
- **Test evidence:** [docs/09-Test-Evidence.md](docs/09-Test-Evidence.md)

---

## Repository Structure

```text
nothstarsuppliermgmt/
├── CLAUDE.md               # Rules Claude Code reads automatically (workflow, coding rules, docs definition of done)
├── CHANGELOG.md            # Change history (Keep a Changelog)
├── .claude/skills/         # 13 committed Claude Code skills (pinned in skills-lock.json)
├── skills-lock.json
├── design-system/northstar/ # MASTER.md + pages/*.md (ui-ux-pro-max design system)
├── northstar.config.json   # Unified service config for backend & frontend
├── package.json            # Root launcher scripts (npm start / npm run dev)
├── start-dev.mjs           # Starts both backend and frontend from northstar.config.json
├── backend/                # FastAPI API, SQLAlchemy ORM, Alembic migrations, seed & pytest
│   ├── alembic/versions/   # Migrations 0001–0013 targeting schema "northstar"
│   ├── app/                # Code by domain: router → service → repository
│   │   ├── auth/           # JWT (15-min expiry), VISIBILITY_MODE config, get_current_user, require_role
│   │   ├── contracts/      # contracts, versions, buckets, visibility predicate
│   │   ├── notifications/  # in-app notifications, reminders/escalations, simulated email log
│   │   ├── reviews/        # unified ReviewCycle workflow (Initial approval, Amendment, Renewal)
│   │   ├── suppliers/      # suppliers, ISO countries, simulated ERP adapter + /erp routes
│   │   ├── users/          # Admin user management
│   │   ├── workspace/      # Tile summary
│   │   └── core/           # audit, concurrency (If-Match / Idempotency-Key), currencies, database, enums, errors, storage
│   ├── data/erp_suppliers.json # Simulated ERP supplier master
│   ├── scripts/export_openapi.py # Generates docs/openapi.yaml from the code
│   ├── tests/              # Pytest suite (235 tests)
│   ├── .env.example        # Environment variable template
│   ├── pyproject.toml      # Ruff & Pytest configuration
│   ├── requirements.txt      # runtime packages
│   ├── requirements-dev.txt  # + pytest, ruff, freezegun
│   └── seed.py             # Idempotent seed script (8 users, 7 suppliers, 8 contracts, synthetic docs)
├── frontend/               # React + TypeScript + Vite + Tailwind CSS + TanStack Query
│   └── src/
│       ├── api/            # client.ts (apiFetch, withRequestConcurrency), auth, contracts, notifications, reviews, suppliers, users
│       ├── components/
│       │   ├── common/     # FieldError, ModalShell, PaginationBar, SearchBar, SearchableSelect, StatusTiles
│       │   ├── contracts/  # ActivityFeed, AssignStepsModal, ContractDetail, ContractList, DelegateStepModal,
│       │   │               # DocumentViewer, EditContractModal, OpenCycleModal, RecordNoticeModal, RenewalOutcomeModal,
│       │   │               # ResubmitCycleModal, ReviewCyclePanel, ReviewPanelModal, UploadVersionModal, CreateContractWizard/
│       │   ├── layout/     # ProfileMenu, Sidebar
│       │   ├── suppliers/  # ErpLookupPanel, QuickSupplierModal, SuppliersView
│       │   └── users/      # UserModal, UsersView
│       ├── pages/          # EmailLogPage, LoginPage, WorkspacePage
│       ├── test/           # Vitest + Testing Library (24 files, 135 tests)
│       └── utils/          # concurrency, countries, docxPreview, format, navigation, useDebouncedValue, validation
├── postman/                # Northstar-MVP1.postman_collection.json (8 API test folders)
└── docs/                   # Documentation set – index in docs/README.md
```

---

## Prerequisites

- **PostgreSQL 17 with `pgvector`** (`pgvector/pgvector:pg17`) running in Docker (`fde-pgvector`) on `localhost:5433` (database: `postgres`, admin user: `fde`)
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
.\.venv\Scripts\pip.exe install -r backend\requirements-dev.txt
```

`requirements.txt` holds runtime packages only; `requirements-dev.txt` adds the test and lint tools. On macOS/Linux use `.venv/bin/` instead of `.\.venv\Scripts\` – `npm start` picks the right one.

### 2. Environment Configuration

Copy `backend/.env.example` to `backend/.env` and verify values:

- `ADMIN_DATABASE_URL`: PostgreSQL URL as `fde` (used by Alembic migrations and `seed.py`)
- `DATABASE_URL`: PostgreSQL URL as least-privilege `northstar_app` role (used by FastAPI at runtime; `INSERT`/`SELECT` only on `audit_events` and `contract_version_files`)
- `VISIBILITY_MODE`: `SCOPED` (MVP1 default, including when unset) or `ALL`. Under `SCOPED`, users see contracts they own, approve, created, or hold the next action on; `PROCUREMENT` sees all non-confidential contracts; `ADMIN` can read all contracts including confidential ones ([ADR-0001](docs/adr/0001-visibility-scoped-and-confidential.md)).
- `ERP_MOCK_FAIL`: `false` by default; `true` simulates an ERP outage for the demo.
- `JWT_EXPIRE_MINUTES`: `15` (`900` seconds)
- `BUSINESS_TIMEZONE`: `Europe/Luxembourg`

### 3. Database Migrations (`northstar` schema)

```powershell
cd backend
..\.venv\Scripts\alembic.exe upgrade head
```

This creates:
- Schema `northstar`, extension `pg_trgm` (inside `northstar`), enums, and sequences (`supplier_code_seq`, `contract_ref_seq`)
- Tables: `users`, `suppliers`, `contracts` (generated `notice_deadline`; `category` and https `source_reference` from `0007`; `confidential` and `created_by_user_id` from `0008`), `contract_versions`, `contract_version_files` (`BYTEA`), `contract_approvals`, `audit_events` (append-only trigger + role grants), `idempotency_keys`, and `alembic_version` – see [docs/05-Data-Model.md](docs/05-Data-Model.md)

### 4. Seed Demo Data

```powershell
cd backend
..\.venv\Scripts\python.exe seed.py
```

Seeds `8` users (`Northstar#2026`), `8` suppliers (`SUP-0001`–`SUP-0008`), `8` contracts (`NS-2026-0001`–`NS-2026-0008`, including confidential `C7` and pilot renewal `C8`), `13` approvals, `10` synthetic PDF/DOCX versions in `northstar.contract_version_files`, and initial `audit_events`.

### 5. Run API Server & Swagger UI

```powershell
cd backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health Check:** `http://127.0.0.1:8000/health`

**API endpoints (`/api/v1`):** full list with roles, headers and error codes in [docs/04-API-Spec.md](docs/04-API-Spec.md); schemas in [docs/openapi.yaml](docs/openapi.yaml) (generated – regenerate with `..\.venv\Scripts\python.exe scripts\export_openapi.py` in `backend/`; never edit it by hand).

### 6. Lint & Run Tests

```powershell
cd backend
..\.venv\Scripts\ruff.exe check app tests seed.py scripts alembic/versions
..\.venv\Scripts\python.exe -m pytest -v
```

Latest run (5 Dec 2026, CC-14): **235 passed**. Details and AC traceability: [docs/09-Test-Evidence.md](docs/09-Test-Evidence.md).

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

Latest run (5 Dec 2026, CC-14): **135 passed** in 24 files; typecheck, lint and build clean.

---

## Postman Collection (`postman/`)

Import [postman/Northstar-MVP1.postman_collection.json](postman/Northstar-MVP1.postman_collection.json) into Postman, or run it with `npx newman run postman/Northstar-MVP1.postman_collection.json` against a running API and a freshly seeded database. Every PATCH/PUT request reads the current `ETag` in a pre-request script and sends `If-Match`. Folders:

1. **Auth** (seed user logins, `401` invalid password, `401` missing token)
2. **Suppliers** (`201` create, `409 SUPPLIER_DUPLICATE`, `422 VALIDATION_ERROR`, `403 FORBIDDEN` for Legal, deactivate/activate)
3. **Contracts** (`201` create, `422 INVALID_DATE_RANGE`, `422 NOTICE_BEFORE_START`, `422 READ_ONLY_FIELD`, `403 FORBIDDEN` for Finance)
4. **Versions** (multipart PDF/DOCX upload & version history)
5. **Approvers** (`200` replace approvers, `422 SELF_APPROVAL_NOT_ALLOWED`, `422 DUPLICATE_APPROVER`, `403 FORBIDDEN` for Business Owner)
6. **Workspace** (summary counts, bucket filters, search, visibility check)

The Auth folder signs in 5 times; sign-in is limited to 5 attempts per minute per client IP (CC-14), so wait a minute before re-running the collection.

---

## Docker, CI and secret scanning (CC-14)

```bash
cp .env.docker.example .env      # set the passwords and a 32+ character JWT_SECRET_KEY
docker compose up --build        # http://localhost:8080 – migrates, seeds, starts the API with the daily scheduler
```

- **CI** – [.github/workflows/ci.yml](.github/workflows/ci.yml) runs on every push and pull request: ruff, migrate + seed + pytest on a clean pgvector database, OpenAPI drift, typecheck, lint, vitest, build, gitleaks over the full history.
- **Pre-commit** – `pip install pre-commit && pre-commit install` once; gitleaks then blocks commits that contain secrets ([.gitleaks.toml](.gitleaks.toml) adds a Groq rule the defaults lack).
- **Runbook** – environment variables, health checks, logs and common situations: [docs/11-Environment-and-Runbook.md](docs/11-Environment-and-Runbook.md).

---

## End-to-End Demo Walkthrough (MVP1)

1. **Start both servers:** Run `npm start` from the root folder (`http://127.0.0.1:5173/` frontend, `http://127.0.0.1:8000/docs` Swagger UI).
2. **Sign in (`S1`):** Open `http://127.0.0.1:5173/` and sign in with `meera.iyer@northstar.test` / `Northstar#2026` (`PROCUREMENT`).
3. **Inspect Workspace (`S2`):** Confirm top tiles show **Due soon `3`**, **Awaiting me `2`**, **At risk `1`**, with `6` non-confidential contracts (`C1`–`C6`) sorted by nearest `notice_deadline` (`Orbit Logistics` first, expired `Helix Print` last; confidential `C7` is visible to Kavya, Nina, and Admin).
4. **Filter & Search (`S3`):** Click **At risk** (shows `Orbit Logistics – Courier SLA`), click again to clear, and type `apex` or `licence` in the search bar (`≥ 2` chars).
5. **Inspect Detail & View Source (`S4`, `S5`):** Select `Apex IT Services – Support Renewal`, review owner, `notice_deadline`, `next_action`, approvals, and recent activity, then click **View source** to open `v3 · Approved version` inline and switch to `v1` to verify the `"Superseded – not the current version"` banner (and new `Document viewed` audit event).
6. **Contract Creation & Suppliers (Procurement/Admin):** Use the collapsible left sidebar to open **Suppliers** (create/edit with searchable 249-country ISO 3166-1 alpha-2 dropdown & mandatory/ISO code validation, deactivate/activate) or **Contract Creation** (3-step wizard: Contract Details → Document Upload → Assign Approvers excluding owner per BR-11) and verify the new contract opens directly in **Workspace**.
7. **Maintain an existing contract (Procurement/Admin):** In the detail panel use **Edit** (only changed fields are saved with `If-Match`; on an approved contract dates and commercial terms are locked with `422 AMENDMENT_REQUIRED`; changing dates while in review asks to confirm that completed reviews reset; only Admin can untick **Confidential**), **Upload new version** (warns before resetting completed reviews; hidden on signed/active/terminated contracts) and **Manage approvers** in the Approvals panel (decided approvers are locked, the owner is never offered).
8. **Resume, duplicate warning and ERP lookup (Procurement/Admin):** Start a contract in **Contract Creation** and leave after step 1 – the list shows **Setup incomplete** and the detail panel offers **Continue setup**, which reopens the wizard at the missing step (within one wizard session, step 2 → 1 **Back** updates the same contract and never creates a second one). Choose *Apex IT Services* with type *Services* to see the **Possible duplicate** warning (acknowledgement is recorded in the audit). In **Suppliers → Register new supplier** use **Look up in ERP (simulated)** to fill the form from the mock ERP master; suppliers saved without an ERP reference show **Unverified**. Set `ERP_MOCK_FAIL=true` in `backend/.env` to demo the ERP outage and Retry.
9. **User Management (`ADMIN` only):** Sign in with `admin@northstar.test` / `Northstar#2026`, open the **Users** sidebar tab, and verify user search, role/status filters, creating a new user, editing profile/role/password, and activating/deactivating accounts (with self-deactivation and self-demotion guardrails).
10. **Pilot Renewal Workflow (CC-04, `C8`):** Sign in as Kavya (`kavya.rao@northstar.test`) or Meera (`meera.iyer@northstar.test`), select **NS-2026-0008** (*Apex IT Services – Managed Support 2025*, At risk), click **Start renewal**, assign Finance (Sofia) + Legal (Daniel) reviewers, review via **Review contract** (try returning with a reason, then resubmit and approve), submit owner recommendation, record the final `RENEW` / `TERMINATE` decision as Procurement/Admin, and record notice proof.
11. **Verify Tests:**
   - Backend: `..\.venv\Scripts\python.exe -m pytest -v` inside `backend/` (`235` tests)
   - Frontend: `npm test` inside `frontend/` (`135` tests across `24` files)
   - Evidence and the four pass/fail checks: [docs/09-Test-Evidence.md](docs/09-Test-Evidence.md)

---

## Claude Code setup

This repo is set up for [Claude Code](https://claude.com/claude-code):

- **`CLAUDE.md`** at the root is read automatically at the start of every session. It holds the workflow
  (spec → plan → build → review), backend and frontend rules, commands, and the "docs to update with every change" table.
- **Skills** are committed in `.claude/skills/` (13 skills, pinned in `skills-lock.json`), so every teammate gets the
  same set: spec-driven-development, planning-and-task-breakdown, incremental-implementation, test-driven-development,
  api-and-interface-design, security-and-hardening, frontend-ui-engineering, accessibility-engineering,
  documentation-and-adrs, code-review-and-quality, git-workflow-and-versioning (addyosmani/agent-skills),
  fastapi-best-practices (ofershap) and ui-ux-pro-max (nextlevelbuilder).
- **Add a missing skill** with the same CLI that wrote `skills-lock.json`. Copy rather than symlink, so the files can
  be committed:

  ```powershell
  npx skills add addyosmani/agent-skills -s <skill-name> -a claude-code --copy -y
  ```

- Every change starts as a spec in `docs/specs/` – see [docs/specs/README.md](docs/specs/README.md).
- Personal settings go in `.claude/settings.local.json` (ignored by git).

---

## Documentation

Full index with owners and "update when": **[docs/README.md](docs/README.md)**.

- [00-Discovery-and-Problem.md](docs/00-Discovery-and-Problem.md) — Problem statement, the 81 discovery answers summarised, open decisions
- [adr/](docs/adr/) — Decision records (visibility, edit rules, confidential, duplicates, ERP, concurrency, legacy link)
- [01-PRD.md](docs/01-PRD.md) — Scope, business rules (`BR-1`–`BR-12`) and functional requirements
- [02-User-Stories.md](docs/02-User-Stories.md) — User stories (`US-1`–`US-11`)
- [03-Acceptance-Criteria.md](docs/03-Acceptance-Criteria.md) — Acceptance criteria (`AC-*`) – the only place ACs live
- [04-API-Spec.md](docs/04-API-Spec.md) & [openapi.yaml](docs/openapi.yaml) — Endpoint contracts and error codes (`openapi.yaml` is generated from the code: `cd backend` → `..\.venv\Scripts\python.exe scripts\export_openapi.py`; never edit it by hand)
- [05-Data-Model.md](docs/05-Data-Model.md) — PostgreSQL schema (Mermaid ER) and seed baseline
- [06-Flows.md](docs/06-Flows.md) — System and user flows (F1–F11)
- [07-Screen-Designs.md](docs/07-Screen-Designs.md) — Current screens (`S1`–`S12`)
- [08-Solution-Design.md](docs/08-Solution-Design.md) — Architecture and solution design
- [09-Test-Evidence.md](docs/09-Test-Evidence.md) — How to run the tests, AC traceability, latest results
- [10-Real-Simulated-Backlog.md](docs/10-Real-Simulated-Backlog.md) — What is real, simulated or backlog
- [specs/](docs/specs/) — Change specs (`CC-01`, `CC-02`)
- [CHANGELOG.md](CHANGELOG.md) — Change history
- [MASTER.md](design-system/northstar/MASTER.md) — UI/UX design system; page rules in [design-system/northstar/pages/](design-system/northstar/pages/)
