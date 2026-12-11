# ADR-0020: Operational hardening – in-process limits and scheduler, config-validated startup

## Status
Accepted (2026-12-05)

## Context
The 5 Dec 2026 repository audit scored production readiness 3/10 because of operations, not code: no CI or container,
a Windows-only run config, no rate limit on sign-in or on the endpoints that call the paid LLM (Groq), unhandled
errors that were never logged, no security headers, and 90/60/30 reminders that only fired when someone clicked
"Run reminders". A Groq key had also been committed in `2fe11cd`, and gitleaks' default rules do not detect Groq keys.
The product owner asked for Phase 1 of the audit's roadmap without new runtime dependencies or migrations.

## Decision
CC-14 decisions D1–D13, approved by the product owner on 5 Dec 2026:

1. **No new runtime dependencies.** The rate limiter, request-ID and security-header middleware, JSON log formatter
   and the scheduler loop are small in-house modules (`app/core/*`, `app/jobs/*`).
2. **Rate limits are in-memory sliding windows, per process.** Sign-in: 5/min per email and per client IP, every
   attempt counted. `/assistant/turn` + `/rag/query`: one per-user budget of 10/min and 200 per business day.
   Over the limit → `429 RATE_LIMITED` with `Retry-After`. With N workers the effective limit is N × the setting;
   a shared store (Redis) is the step when the API is scaled out.
3. **Failed sign-ins go to the `app.security` log, not `audit_events`.** `audit_events.actor_user_id` is NOT NULL and an
   unknown email has no actor; adding one needs a migration and a system user. An unknown email still runs one bcrypt
   check against a dummy hash so response time does not reveal accounts.
4. **Daily job in-process, guarded by a Postgres advisory lock.** Started from the app lifespan when
   `SCHEDULER_ENABLED=true`, at `SCHEDULER_RUN_AT` in `BUSINESS_TIMEZONE`; catches up a missed run on start;
   recorded in the audit trail as the active Procurement/Admin user named in `SCHEDULER_ACTOR_EMAIL`. The same job
   runs from cron with `python -m app.jobs.daily`. `POST /notifications/run-reminders` keeps its current roles.
5. **Unsafe configuration stops the app.** Short or placeholder `JWT_SECRET_KEY`, placeholder passwords, or a `*`
   CORS origin in production raise `ConfigError` at startup, naming the setting but never its value.
6. **Error envelope unchanged.** Request IDs travel in the `X-Request-ID` header only.
7. **Secret scanning uses `.gitleaks.toml`** (default rules + a Groq rule) in pre-commit and CI over full history.
   History is not rewritten; the `2fe11cd` finding goes into `.gitleaksignore` only after the key is revoked.

## Consequences
- Login brute force and LLM cost abuse are bounded; alerts fire without a human; every 500 is traceable by request ID.
- Counters reset when a process restarts and are not shared between workers (documented in the runbook).
- A second Postman collection run within a minute of the first hits the per-IP sign-in limit (5 logins per run).
- Moving to Redis-backed limits, a durable job queue, or audit rows for failed logins are later, separate decisions.
