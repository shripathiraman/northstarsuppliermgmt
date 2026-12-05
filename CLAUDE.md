# CLAUDE.md – Northstar Supplier Contract Management (Testleaf FDE Week 8)

Read this before every task. Business context: docs/00-Discovery-and-Problem.md. Decisions: docs/adr/.

## Stack and layout
- Backend: Python 3.13, FastAPI, SQLAlchemy async, Alembic, PostgreSQL (schema `northstar`) – `backend/app/<domain>/` (assistant, auth, contracts, dashboard, documents, knowledge, notifications, reviews, suppliers, users, workspace, jobs, core); MCP server in `backend/mcp_server/`.
- Frontend: React + TypeScript + Vite + Tailwind + TanStack Query – `frontend/src/` (api, components/{assistant,common,contracts,dashboard,documents,knowledge,layout,suppliers,users}, pages, utils, test).
- Design system: `design-system/northstar/MASTER.md`; page rules in `design-system/northstar/pages/`.
- Specs: `docs/specs/CC-<nn>-<slug>.md`. ACs: `docs/03-Acceptance-Criteria.md` (only place ACs live).

## Commands (Windows, from repo root)
- Setup: `.\.venv\Scripts\pip.exe install -r backend\requirements-dev.txt` (runtime deps only in `requirements.txt`) · `pre-commit install` (gitleaks).
- Backend: `cd backend` → `..\.venv\Scripts\ruff.exe check app tests seed.py scripts mcp_server` · `..\.venv\Scripts\alembic.exe upgrade head` · `..\.venv\Scripts\python.exe -m pytest -v`
- Frontend: `cd frontend` → `npm run typecheck` · `npm run lint` · `npm test`
- OpenAPI: `cd backend` → `..\.venv\Scripts\python.exe scripts\export_openapi.py` (never edit docs/openapi.yaml by hand)
- Run app: `npm start` (root; also macOS/Linux) · full stack: `docker compose up --build` (needs root `.env` from `.env.docker.example`) · daily job by hand: `cd backend` → `..\.venv\Scripts\python.exe -m app.jobs.daily`
- CI: `.github/workflows/ci.yml` runs all of the above on a clean database plus OpenAPI drift and gitleaks; keep it green. Settings and runbook: `docs/11-Environment-and-Runbook.md`.

## Workflow for every change
1. **spec-driven-development** – write or update `docs/specs/CC-<nn>-*.md`; get human approval before code.
2. **planning-and-task-breakdown** – small tasks, each independently testable.
3. **incremental-implementation** + **test-driven-development** – one task at a time; test first; one commit per task (`feat(CC-nn Tn): …`, `fix(…)`, `docs(…)`).
4. **code-review-and-quality** before each commit; **security-and-hardening** for anything touching access, visibility or audit.
5. Update the spec's "Delivery status" section at the end.

## Backend rules (fastapi-best-practices + project specifics)
- Code by domain: router → service → repository; no business logic in routers.
- Existence/visibility checks are dependencies (e.g. `valid_visible_contract`); never query contracts without `visibility_predicate`.
- Errors: raise `AppError(status, CODE, message, details)`; codes are UPPER_SNAKE and listed in docs/04-API-Spec.md.
- Updates require `If-Match` (428/409); creates accept `Idempotency-Key`. Use `check_expected_version` and `run_idempotent`.
- Every write records an audit event; denials record `PERMISSION_DENIED`. Audit is append-only.
- Validation in Pydantic schemas (`StrictSchema`, `extra="forbid"`); async all the way.
- New settings: add to the domain's `BaseSettings`, `backend/.env.example` and `docs/11-Environment-and-Runbook.md`; secrets never get a default value. Log with `logging.getLogger(__name__)` (the request id is added automatically); never log passwords, tokens or question text.
- Endpoints that call the LLM depend on `enforce_llm_quota`; new error codes such as `RATE_LIMITED` go in docs/04.
- Migrations: new reversible file per change (`00NN_<slug>.py`); never edit an applied migration.
- Tests: async client with `ASGITransport`; prefer `app.dependency_overrides` over monkeypatching; name tests `test_ac_<story>_<n>_<what>`; every write in a test sends `If-Match`.

## Frontend rules (ui-ux-pro-max + frontend-ui-engineering + accessibility-engineering)
- Read MASTER.md and the page file before UI work; use existing tokens `var(--color-*)`, `SearchableSelect`, `FieldError`, `ModalShell`; no new colours or fonts.
- API calls only through `src/api/*` (`apiFetch`); writes wrapped in `withRequestConcurrency({ ifMatch, idempotencyKey })`.
- Role-gated controls are hidden for roles that can never use them; state-based limits are disabled with a reason.
- Pre-delivery: Lucide icons (no emojis), `cursor-pointer` on clickables, visible focus, 4.5:1 contrast, `prefers-reduced-motion`, check 375/768/1024/1440 px, dialogs trap focus and close on Escape.
- Vitest + Testing Library; test titles start with the AC ID (`it("AC-8.44 …")`).

## Definition of done – docs to update with every change
| Change | Update |
|---|---|
| New/changed behaviour | `docs/03-Acceptance-Criteria.md` (new AC IDs + coverage matrix) and tests named after them |
| Endpoint, schema or error code | regenerate `docs/openapi.yaml`; `docs/04-API-Spec.md` tables; Postman collection |
| Table/column/migration | `docs/05-Data-Model.md` (Mermaid ER + seed tables) |
| New user flow | `docs/06-Flows.md` (Mermaid) |
| New/changed screen | `docs/07-Screen-Designs.md` + `design-system/northstar/pages/<page>.md` |
| Component/module added | `docs/08-Solution-Design.md` |
| Business decision | new ADR in `docs/adr/` (documentation-and-adrs) |
| Real/simulated/backlog shifts | `docs/10-Real-Simulated-Backlog.md` |
| Setting, run command or log event | `docs/11-Environment-and-Runbook.md`, `.env.example` / `.env.docker.example` |
| Any merged change | `CHANGELOG.md`; test counts in README; `docs/09-Test-Evidence.md` if ACs changed |

## Ask the human before
- Any business rule not in a discovery answer, ADR or approved spec.
- Adding a dependency, adding or editing a migration, changing an existing API response shape.
- Deleting or weakening a test; changing `visibility_predicate`, audit or concurrency rules.

## Never
- Commit secrets (`backend/.env`); log passwords or tokens.
- Let AI features approve, sign, renew or bypass permissions (brief: "AI never approves, signs or renews").
