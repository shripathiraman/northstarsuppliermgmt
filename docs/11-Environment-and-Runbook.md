---
title: Environment variables and runbook
updated: 2026-12-05
source: CC-14 (audit Phase 1), ADR-0020
---

# Environment variables and runbook

How to configure, run, check and operate Northstar. Settings are read from `backend/.env` (local) or the process
environment (Docker, CI); the environment wins. Templates: `backend/.env.example` (local) and `.env.docker.example`
(compose).

## 1. Environment variables

### Required

| Variable | Used by | Notes |
|---|---|---|
| `ADMIN_DATABASE_URL` | Alembic, `seed.py` | Owner/superuser connection (creates schema, extensions, role `northstar_app`) |
| `DATABASE_URL` | API, daily job, tests | Connects as `northstar_app` (least privilege; RLS applies on `document_chunks`) |
| `NORTHSTAR_APP_PASSWORD` | Migration 0001 | Password given to `northstar_app`; must match `DATABASE_URL` |
| `JWT_SECRET_KEY` | API | **32+ characters**; the API refuses to start otherwise or with the example placeholder |

### Runtime (CC-14)

| Variable | Default | Notes |
|---|---|---|
| `APP_ENV` | `development` | `development` \| `test` \| `production`. Production adds HSTS and refuses a `*` CORS origin |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated. Not needed behind the compose nginx (same origin) |
| `LOG_LEVEL` | `INFO` | Root log level |
| `LOG_FORMAT` | `text` | `json` writes one JSON object per line (Docker sets it) |
| `LOGIN_ATTEMPTS_PER_MINUTE` | `5` | Per email and per client IP |
| `LLM_REQUESTS_PER_MINUTE` | `10` | Per user, shared by `/assistant/turn` and `/rag/query` |
| `LLM_REQUESTS_PER_DAY` | `200` | Per user per business day |
| `SCHEDULER_ENABLED` | `false` | `true` in compose. Starts the daily job in the API process |
| `SCHEDULER_RUN_AT` | `06:00` | `HH:MM` in `BUSINESS_TIMEZONE` |
| `SCHEDULER_ACTOR_EMAIL` | – | Active PROCUREMENT or ADMIN user recorded as the actor; required when the scheduler is on |

### Business and features

| Variable | Default | Notes |
|---|---|---|
| `DB_SCHEMA` | `northstar` | |
| `VISIBILITY_MODE` | `SCOPED` | `ALL` \| `SCOPED` ([ADR-0001](adr/0001-visibility-scoped-and-confidential.md)) |
| `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | `HS256` / `15` | |
| `BUSINESS_TIMEZONE` | `Europe/Luxembourg` | Business day for buckets, reminders, LLM daily cap |
| `MAX_UPLOAD_BYTES` | 20 MB | nginx allows 25 MB bodies |
| `FINANCE_REVIEW_THRESHOLD`, `REVIEW_DUE_BUFFER_DAYS` | see `.env.example` | Review cycle rules (CC-06) |
| `SEED_USER_PASSWORD` | – | Password of the seeded demo users |
| `ERP_MOCK_FAIL` | `false` | `true` simulates an ERP outage |
| `ANSWER_PROVIDER` | `extractive` | `groq` calls Groq for answers and routing; needs `GROQ_API_KEY` |
| `GROQ_API_KEY`, `GROQ_MODEL` | – | Never commit the key; gitleaks blocks it |
| `RAG_MODE`, `EMBEDDING_MODEL`, `FASTEMBED_CACHE_DIR` | `hybrid`, `BAAI/bge-small-en-v1.5`, `backend/.cache/fastembed` | `NORTHSTAR_DISABLE_FASTEMBED=1` forces keyword-only |

## 2. Run

| Where | Command | Notes |
|---|---|---|
| Local dev (Windows/macOS/Linux) | `npm start` (repo root) | Backend on :8000 (`--reload`), Vite on :5173. Scheduler off |
| Docker | `cp .env.docker.example .env`, set secrets, `docker compose up --build` | http://localhost:8080. `migrate` runs Alembic and, with `SEED_DEMO_DATA=true`, the seed |
| Daily job by hand / cron | `cd backend && python -m app.jobs.daily` | Exit 0 ran, 3 skipped (another runner), 2 config error, 1 failed |

Behind a reverse proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips <proxy ip>` (the API image does this) so
the sign-in limit sees the real client IP. Never publish the API port directly when forwarded headers are trusted.

## 3. Checks

| Check | Healthy |
|---|---|
| `GET /health` | `200 {"status":"ok"}` – process is up |
| `GET /health/ready` | `200 {"status":"ready"}`; `503` means the database is unreachable |
| Daily job | One `REMINDERS_RUN` audit event per business day; logs `Daily job finished` with counts |
| CI | `.github/workflows/ci.yml` green: backend, frontend, secret scan |

## 4. Logs

- Every line carries `request_id`; responses carry the same value in `X-Request-ID`. Ask users for it when they report an error.
- `app.security` logger: `LOGIN_FAILED` (email, client IP, user_found), `LOGIN_RATE_LIMITED`, `LLM_RATE_LIMITED`,
  `LLM_DAILY_LIMIT`. Passwords and tokens are never logged.
- `app.jobs.*`: `Scheduler started`, `Daily job started/finished/skipped`, `Daily job missed today's run; catching up now`,
  `Daily job failed` (with stack trace).
- `app.core.exceptions`: `Unhandled error on <method> <path>` with stack trace (the client sees only `INTERNAL_ERROR`).

## 5. Common situations

| Situation | What to do |
|---|---|
| API exits with `Unsafe configuration: …` | Fix the named setting (secret length, placeholder, production CORS) |
| `SCHEDULER_ACTOR_EMAIL is required…` / `Daily job not run` | Set it to an active PROCUREMENT or ADMIN user |
| No reminders today | Check logs for `Daily job failed`; run `python -m app.jobs.daily`; it is idempotent |
| Users get `429 RATE_LIMITED` on sign-in | Wait `Retry-After` seconds. Counters are per process and reset on restart. A Postman run signs in 5 times: wait a minute before re-running it |
| Assistant says the question limit is reached | Per-user budget; raise `LLM_REQUESTS_PER_DAY` if justified, then restart |
| Secret found by gitleaks | Revoke the secret first, remove it from the code, then add the reviewed fingerprint to `.gitleaksignore` with a reason |

## 6. Known limits (pilot)

- Rate-limit counters live in each API process; with N workers the effective limit is N × the setting (ADR-0020).
- Extraction and embedding still run in the API process (`BackgroundTasks`); a crash loses the job (audit Phase 3).
- File bytes are stored in PostgreSQL; back up the `pgdata` volume (audit Phase 3: object storage).
