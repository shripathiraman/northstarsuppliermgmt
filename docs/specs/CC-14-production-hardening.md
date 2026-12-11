# CC-14 – Production hardening (audit Phase 1)

> **Status:** Built (5 Dec 2026), except T1, which the owner does by hand. Approved (5 Dec 2026) – product owner approved D1–D13 in chat: in-house limiter and scheduler (no new runtime dependencies); scheduler actor from `SCHEDULER_ACTOR_EMAIL`; failed logins to the security log; `GET /users` shape change deferred to Phase 2.
>
> **Source:** `docs/Northstar CLM – Repository Audit (5 Dec 2026).md` (Security, Backend architecture, Roadmap "Critical").
> **Follows:** `CLAUDE.md` workflow; `security-and-hardening` for T5–T8, `fastapi-best-practices` throughout.
> **Branch:** `feature/cc-14-production-hardening` (the demo branch stays frozen until after 6 Dec).

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T1 | **Open – owner** | – | Revoke the Groq key, then uncomment its line in `.gitleaksignore`. Until then the CI secret scan fails on purpose. |
| T2 | Done | `459ccee` | `{venv}uvicorn` in `northstar.config.json`; `npm run backend/frontend` reuse `start-dev.mjs`. `httpx` stays a runtime dependency (Groq client, MCP server). |
| T3 | Done | `db07618` | AC-24.1–24.3 red first (missing module), then `core/startup.py`. The local `backend/.env` was checked to pass (booleans only, no values printed). |
| T4 | Done | `71a595b` | AC-24.4–24.7 red (7 failed), then green. The 500 handler reads the id from `request.state`, because it runs outside the middleware stack. |
| T5–T6 | Done | `5ec0f76` | One commit (shared limiter and test file). |
| T7 | Done | `0ac6a38` | AC-24.14–24.17 red (missing module), then green. The CLI was checked only on its config-error path, so that the demo database got no reminders. |
| T8 | Done | `f877c65` | AC-24.18/24.19 red (3 failed), then green. |
| T9 | Done | `f2013fa` | The backend job was replayed locally on a fresh pgvector container: migrate, seed (22 docs indexed) and 235 passed. |
| T10 | Done | `ae49bda` | `docker compose up --build` on an isolated project: all services healthy; checks listed in docs/09. Torn down with volumes. |
| T11 | Done | `docs(CC-14 T11)` commit | 03 (US-24 + matrix), 04, `openapi.yaml` (in T9), Postman, 08, 09, 10, new 11, ADR-0020, docs/ADR indexes, CLAUDE.md, README, CHANGELOG. |

**Deviations from this spec**
- T0: the spec commit also carried two staged removals from T2 (`backend/uv.lock`, `frontend/tsconfig.tsbuildinfo`). History was not rewritten.
- T5/T6: the tests were written before the code but were not run red first; they were run only once the code existed (11 passed).
- D10 / AC-24.20: the audit's wildcard finding does not reproduce. Keyword tokens match `[a-z0-9]{3,}`, so `%` and `_` never reach `ILIKE`. `escape_like` was added as defence in depth, and AC-24.20 now pins the token property instead of "matches literally".
- D13: gitleaks v8.30.1 default rules do **not** detect Groq keys; the history scan passed with them. `.gitleaks.toml` adds a `groq-api-key` rule, which finds the key in `2fe11cd`. A test fixture (an idempotency-key literal) is accepted in `.gitleaksignore`.
- `docs/openapi.yaml` was regenerated in T9 instead of T11, because the CI drift check needs it.
- Found while testing: one Postman collection run signs in exactly 5 times, the per-IP limit. A second run within a minute gets 429. This is documented in the README and the runbook.

**Verification** (5 Dec 2026)
- `ruff check app tests seed.py scripts mcp_server` ✅ · `pytest` ✅ **235 passed** (186 + 49), on the dev database and on a clean one · `npm run typecheck` ✅ · `npm run lint` ✅ · `npm test` ✅ 135 passed / 24 files · `npm run build` ✅ · `docker compose up --build` ✅ · gitleaks: 1 expected finding (T1 open).

## 1. Why

The 5 Dec audit scored production readiness 3/10. The reason was operations, not code: no CI and no container, a run config that works only on Windows, no rate limiting on login or on the paid LLM endpoints, unhandled errors that are never logged, no security headers, and reminders that run only when someone clicks a button. Rotating the leaked Groq key is done by hand outside this change set (it is a precondition, see T1).

## 2. Scope

In scope: CI, secret scanning, configuration, logging and readiness, rate limits, the reminder scheduler, security headers, Docker, and the matching docs.

Out of scope (audit Phase 2 and later): docs drift beyond what this change touches, migration 0019 indexes, dead code removal, splitting `WorkspacePage` or `reviews/service.py`, a job queue, object storage.

## 3. Decisions (to be approved)

- **D1 No new runtime dependencies.** The rate limiter, JSON log formatter, request-ID and security-header middleware, and the scheduler loop are small in-house modules. Pre-commit, gitleaks and Docker are developer and CI tooling, not app dependencies.
- **D2 Rate limits are in-memory, per process.** Sliding window. Login: 5 attempts a minute per client IP and 5 a minute per email. LLM endpoints (`POST /assistant/turn`, `POST /rag/query`): 10 a minute and 200 a day per user. All limits are settings. Over the limit, the endpoint returns `429 RATE_LIMITED` with `Retry-After`. With several workers each one keeps its own counters. That is acceptable for a pilot; Redis is the later step.
- **D3 Failed logins are written to the security log, not the audit table.** `audit_events.actor_user_id` is NOT NULL, so an unknown email has no actor. Recording them in the table would need a migration and a system user.
- **D4 Timing-safe login.** When no user matches, the password is checked against a fixed dummy bcrypt hash.
- **D5 Scheduler.** An asyncio loop started in the app lifespan, turned on by `SCHEDULER_ENABLED` (default off in dev and tests, on in Docker). It runs once a day at `SCHEDULER_RUN_AT` (default `06:00`, `BUSINESS_TIMEZONE`). A Postgres advisory lock ensures only one worker runs it. The same job can be run by hand: `python -m app.jobs.daily`. The job runs `run_reminders` (already idempotent) as the active user named in `SCHEDULER_ACTOR_EMAIL`, then deletes expired `idempotency_keys`. Start, end, counts and failures are logged. `POST /notifications/run-reminders` stays open to Procurement and Admin as it is today.
- **D6 Error responses keep their shape.** Every response carries an `X-Request-ID` header (taken from the request if it is a valid id, otherwise generated). Unhandled errors are logged with `logger.exception` and the request ID. The error envelope does not change.
- **D7 Readiness.** `GET /health` stays as it is (liveness). New `GET /health/ready` runs `SELECT 1` and returns `200 {"status":"ready"}` or `503 {"status":"unavailable"}`. Neither needs authentication.
- **D8 Config.** New settings: `APP_ENV` (`development`|`test`|`production`), `CORS_ORIGINS` (comma-separated; the default stays the two localhost:5173 origins), `LOG_LEVEL`, `LOG_FORMAT` (`text`|`json`). At startup the app refuses to start if `JWT_SECRET_KEY` is shorter than 32 characters, or if any secret still holds an example placeholder (`replace-with…`, `change_me…`). With `APP_ENV=production`, it also refuses a wildcard CORS origin.
- **D9 Security headers on API responses.** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (not on `/docs` and `/redoc`, which load Swagger assets). HSTS is sent only when `APP_ENV=production`. The SPA's CSP (`script-src 'self'`) is set by the nginx config in the web image, not by Vite dev.
- **D10 Search hardening.** RAG keyword scoring escapes `%` and `_` with `escape_like` (`knowledge/repository.py:345`).
- **D11 Requirements.** `requirements.txt` keeps runtime packages only. A new `requirements-dev.txt` holds `-r requirements.txt` plus pytest, pytest-asyncio, httpx, freezegun and ruff. `uv.lock` (3 lines, not in use) is deleted.
- **D12 Cross-platform run.** `start-dev.mjs` and the root scripts use `.venv/bin/` on macOS and Linux and `.venv\Scripts\` on Windows.
- **D13 Gitleaks.** Pre-commit hook plus a CI job. The finding for the revoked Groq key in commit `2fe11cd` is listed in `.gitleaksignore`, only after the key has been revoked. History is not rewritten.

## 4. Tasks

| ID | Task | Test first |
|---|---|---|
| T1 | Precondition (manual, owner): revoke and rotate the Groq key | – |
| T2 | Split requirements, remove `uv.lock`, stop tracking `tsconfig.tsbuildinfo`, cross-platform run (D11, D12) | Existing suites green |
| T3 | Settings: `APP_ENV`, `CORS_ORIGINS`, log settings, startup secret validation (D8) | `test_hardening_config.py` AC-24.1–24.3 |
| T4 | Request ID, JSON logging, logged 500s, `/health/ready` (D6, D7) | `test_observability.py` AC-24.4–24.7 |
| T5 | Login rate limit, security log of failed logins, dummy-hash timing (D2–D4) | `test_rate_limits.py` AC-24.8–24.11 |
| T6 | LLM per-user limits on `/assistant/turn` and `/rag/query` (D2) | `test_rate_limits.py` AC-24.12–24.13 |
| T7 | Daily job: scheduler loop, advisory lock, CLI, idempotency-key purge (D5) | `test_daily_job.py` AC-24.14–24.17 |
| T8 | Security headers middleware and the `escape_like` fix (D9, D10) | `test_security_headers.py` AC-24.18–24.20 |
| T9 | CI: GitHub Actions (backend with a pgvector service + migrate + seed + ruff + pytest; frontend with typecheck, lint, vitest, build; gitleaks), pre-commit config, `.gitleaksignore` (D13) | The workflow runs green on push |
| T10 | Docker: `backend/Dockerfile` (non-root), `frontend/Dockerfile` (build → nginx with CSP and an `/api` proxy), `docker-compose.yml` (db, migrate, api, web), `.dockerignore` | `docker compose up` → login works at `http://localhost:8080` |
| T11 | Docs: `CLAUDE.md` (layout, commands, CI), 03 (US-24 + matrix), 04 (`RATE_LIMITED`, `/health/ready`, headers), `openapi.yaml`, Postman, 08, 10, new `docs/11-Environment-and-Runbook.md`, ADR-0020, CHANGELOG, README, 09, delivery status | – |

## 5. Acceptance criteria to add (US-24 Operational hardening)

- **AC-24.1 [API]** The app does not start when `JWT_SECRET_KEY` is under 32 characters or still holds a placeholder; the error names the setting, not its value.
- **AC-24.2 [API]** CORS allows exactly the origins in `CORS_ORIGINS`; any other origin gets no `Access-Control-Allow-Origin`.
- **AC-24.3 [API]** With `APP_ENV=production`, a `*` origin is refused at startup.
- **AC-24.4 [API]** Every response has an `X-Request-ID`; a valid incoming id is echoed back unchanged.
- **AC-24.5 [API]** An unhandled error returns the unchanged `500 INTERNAL_ERROR` envelope and logs one ERROR record with the request ID and stack trace.
- **AC-24.6 [API]** `GET /health/ready` returns 200 when the database answers.
- **AC-24.7 [API]** `GET /health/ready` returns 503 when the database does not answer.
- **AC-24.8 [API]** The 6th login attempt within a minute for one email returns `429 RATE_LIMITED` with `Retry-After`, even when the password is correct.
- **AC-24.9 [API]** The 6th attempt within a minute from one IP returns 429, across different emails.
- **AC-24.10 [API]** Once the window has passed, login works again.
- **AC-24.11 [API]** A failed login writes a WARNING security log with the email and client IP, never the password.
- **AC-24.12 [API]** The 11th `/assistant/turn` request in a minute from one user returns 429; another user is not affected.
- **AC-24.13 [API]** The 201st LLM request in a business day from one user returns 429; the cap resets the next day.
- **AC-24.14 [API]** The daily job creates the same reminders as `run-reminders` and audits `REMINDERS_RUN` with the configured actor.
- **AC-24.15 [API]** A second run on the same day creates no duplicate reminders.
- **AC-24.16 [API]** The daily job deletes expired idempotency keys and keeps live ones.
- **AC-24.17 [API]** When the advisory lock is held, the job skips and logs that it skipped.
- **AC-24.18 [API]** API responses carry nosniff, `X-Frame-Options: DENY`, `Referrer-Policy` and a `default-src 'none'` CSP; `/docs` has no CSP.
- **AC-24.19 [API]** HSTS is sent only with `APP_ENV=production`.
- **AC-24.20 [API]** RAG keyword tokens never contain `LIKE` wildcards, and each token is passed through `escape_like` (see the deviation on D10).

## 6. Tests and definition of done

- New tests follow `test_ac_24_<n>_<what>`. Limiter and scheduler state is reset per test through dependency overrides or fixtures. The time-based tests use the existing freezegun clock.
- All existing tests stay green. No test is removed or weakened.
- `ruff`, `pytest`, `typecheck`, `lint`, `npm test` and `build` all pass, and CI is green on the branch.

## 7. Guardrails

- No change to `visibility_predicate`, the audit rules (append-only, `PERMISSION_DENIED`) or the concurrency rules.
- No migration. No change to an existing response shape (only new headers, the new `429` and the new `/health/ready`).
- No secrets in the repo, the images or the CI logs. CI uses throwaway credentials that exist only in the workflow file.
- AI features stay read-only.
