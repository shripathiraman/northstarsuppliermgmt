# Northstar CLM – Repository Audit

Dec 5, 2026 · @Shripathi Raman R

## Verdict

The question "is it production ready?" is the wrong test for a Week 8 build. Measured against production, the answer is no. Measured as a demo-grade MVP, the code is stronger than most production systems on access control and data integrity. The three risks that matter are not the ones the audit prompt focuses on:

1. **\[Certain\] A live Groq API key is in git history and is still in use.** In commit `2fe11cd` (5 Dec, 05:47) the key was hard-coded as the default in `backend/app/knowledge/config.py`. Commit `c7580cc` removed it, but it stays in the history of `origin/feature_shri_imp_be_best_practice`. `backend/.env` still uses the same key, and its own comment says "rotate this key". \[Likely\] The GitHub repo is private: an unauthenticated request returns 404. Even so, rotate the key today.
2. **\[Certain\] The app has no way to run anywhere except your Windows laptop.** There is no CI, no Dockerfile and no deployment config. `northstar.config.json` starts `..\.venv\Scripts\uvicorn.exe`, and CORS is hard-coded to `localhost:5173` in `app/main.py`.
3. **\[Certain\] The docs no longer match the code.** Thirteen change sets (CC-01 to CC-13) landed in 7 days. The PRD, data model, solution design and indexes stopped at 29 Nov, while the code reached migration 0018.

**Do not refactor anything before the 6 Dec demo.** Rotate the key and check that the seeded demo path works. Leave everything else in this document until after the demo.

### How this was checked

- **Scope:** `D:\nothstarsuppliermgmt`, branch `feature_shri_imp_be_best_practice`, HEAD `70c97bd`, clean working tree, 469 tracked files.
- **Run and passed:**
  - `tsc --noEmit`: 0 errors.
  - ESLint: clean.
  - Ruff on `app` and `mcp_server`: clean.
  - Vitest: 135 of 135 tests passed, across 24 files.
  - `vite build`: succeeded.
  - `npm audit --omit=dev`: 0 vulnerabilities. The frontend checks ran in a Linux copy, because your `node_modules` holds Windows-only binaries.
- **Not run:** backend pytest. Your PostgreSQL (Docker, port 5433) can't be reached from where I worked. The backend test claims below come from your test files and `docs/09`, not from a run.
- **Not seen:** the live UI. The dev server at `127.0.0.1:5173` wasn't running when I tried it. The UI/UX section is based on the code only.
- **Confidence tags:** \[Certain\] = checked in the code or by running a tool. \[Likely\] = a strong inference from the code. \[Guessing\] = judgment with no direct evidence.

## Security audit

One Critical finding: the leaked Groq key. The other common OWASP failures are handled well, so I checked each one rather than assuming it was there.

| Severity | Finding | Evidence | Exploit / impact | Fix |
| --- | --- | --- | --- | --- |
| Critical | \[Certain\] Live Groq API key in git history | Commit `2fe11cd`, file `app/knowledge/config.py`, `groq_api_key: str = "gsk_1hBx…"`. Pushed to `origin/feature_shri_imp_be_best_practice`. The same value is in `.env` today | Anyone with repo access, now or later (a mentor, a fork, or the repo made public), can spend your Groq quota or read prompt traffic | Revoke the key in the Groq console. Add `gitleaks` as a pre-commit hook. A history rewrite is optional once the key is revoked |
| High | \[Certain\] No rate limit or lockout on `POST /auth/login` | `auth/router.py`: no limiter anywhere in `app/` | Unlimited password guessing. Every demo user shares the published password `Northstar#2026` (README step 2) | Add `slowapi`: 5 attempts per minute per IP and per email. Audit failed logins too, not just successful ones |
| High | \[Certain\] No quota on the paid LLM endpoints | `/assistant/turn` and `/rag/query` call Groq on every request (10 s timeout, no per-user limit) | Any signed-in user can script requests and burn the Groq budget | Set a per-user rate limit and a daily token budget. Record usage in the audit log |
| Medium | \[Certain\] Unhandled errors are swallowed without logging | `core/exceptions.py:102–107` returns 500 and never logs. Only 15 `logger.` calls exist, across 6 files | Attacks and bugs leave no trace, so incident response is blind | Call `logger.exception` in the handler. Add a request ID and structured JSON logs |
| Medium | \[Certain\] No security headers | No CSP, HSTS or `X-Frame-Options` middleware. `nosniff` is set only on file downloads | The JWT lives in `sessionStorage` (`api/client.ts:51–64`), so any XSS steals the session | Set a strict CSP (`script-src 'self'`) through the reverse proxy or middleware |
| Medium | \[Certain\] CORS origins and run config are hard-coded | `main.py`: `allow_origins=["http://localhost:5173", …]` | Any deployment means editing code. The temptation is `*` with credentials | Move the origins into settings and validate them at startup |
| Low | \[Certain\] Login timing reveals whether an account exists | bcrypt runs only when a user row is found (`auth/router.py`) | An attacker can enumerate valid emails by response time | Verify against a dummy hash when the user is missing |
| Low | \[Certain\] Any signed-in user can list every active user with email | `GET /users` needs only `get_current_user` | Staff directory harvesting | Return name and id only, or restrict to write roles |
| Low | \[Certain\] Wildcards not escaped in RAG keyword scoring | `knowledge/repository.py:345` uses `f"%{tok}%"` without `escape_like` | `%` or `_` in a question distorts the ranking. Not an injection, because the value is still bound | Wrap the term in `escape_like(tok)` |

**Checked and passed** \[Certain\]:

- **SQL injection:** every query uses bound parameters, and search input goes through `escape_like`.
- **Authentication and authorization:** every route depends on `get_current_user`, `require_role` or a `valid_*` dependency, and every 403 is audited.
- **IDOR:** visibility is enforced by one `visibility_predicate`, and invisible contracts return 404.
- **CSV injection:** `_csv_safe` guards the export.
- **Uploads:** magic-byte checks, a chunked 20 MB limit and sanitized file names.
- **DOCX preview XSS:** the preview goes through an allowlist sanitizer (`utils/docxPreview.ts`).
- **Database-level protection:** `FORCE ROW LEVEL SECURITY` on `document_chunks` under a non-owner role (`northstar_app`), and an append-only trigger on `audit_events`.
- **LLM data protection:** confidential chunks are never sent to Groq (`knowledge/generate.py:85`).
- **CSRF:** low risk, because authentication uses a bearer header, not cookies.

&#91;Likely\] One residual LLM risk remains: text inside an uploaded non-confidential document can carry prompt-injection instructions to the Groq answer step. The citation validator limits the damage but does not stop the model from following those instructions.

## Documentation cleanup

You have plenty of documentation; the problem is that it has drifted. Docs written on 29 Nov now describe a system that was rebuilt three times since. I found no Markdown file that is safe to delete outright. The value of the set is the decision trail.

| File | Status | Issue | Recommendation |
| --- | --- | --- | --- |
| `docs/01-PRD.md` | Outdated | \[Certain\] Header says `updated: 2026-11-29`, "MVP1 workspace". It doesn't mention documents, RAG, the assistant, the dashboard or the supplier lifecycle | Rewrite scope and business rules up to CC-13 |
| `docs/02-User-Stories.md` | Outdated | \[Certain\] Last change 29 Nov. US-17 to US-23 exist only in `03` | Add the stories and link to the ACs in `03` instead of repeating them |
| `docs/05-Data-Model.md` | Misleading | \[Certain\] Line 5: "migrations `0001`–`0008`". There are 18 | Regenerate the ER diagram from the models. Cover `review_*`, `documents*`, `document_chunks`, `notifications` |
| `docs/08-Solution-Design.md` | Misleading | \[Certain\] The architecture diagram still shows an `approvers` router and a `contract_approvals` table, both removed in migration 0013. It doesn't show RAG, MCP or the assistant | Redraw the component diagram |
| `docs/09-Test-Evidence.md` | Inconsistent | \[Certain\] Claims 186 backend tests. `docs/10` says 184 + 132. The repo has 169 `def test_` functions (parametrized cases may account for the gap) | Generate the counts from a CI run, never type them by hand |
| `docs/10-Real-Simulated-Backlog.md` | Mostly current | \[Certain\] Says e-signature is "not even simulated". \[Likely\] That conflicts with your 1 Dec decision to put a simulated e-signature in scope | Decide, then align |
| `docs/README.md` | Incomplete | \[Certain\] Links only specs CC-01 to CC-03. CC-04 and CC-06 to CC-13 are missing | Point to `specs/README.md` as the index |
| `docs/adr/README.md` | Incomplete | \[Certain\] The ADR list skips 0013 and 0014. `ADR-0013-…md` breaks the file naming pattern | Rename it to `0013-…` and add both to the index |
| `docs/specs/CC-07-…md` | Wrong status | \[Certain\] Status says "Draft", but `ContractPage` and `SupplierPage` are built | Set it to Built or Verified |
| `docs/specs/CC-04-…md` | Superseded | \[Certain\] Superseded by CC-06 (stated in its header) | Move to `docs/archive/` |
| `CLAUDE.md` | Outdated, high impact | \[Certain\] Its component list (`common, contracts, layout, suppliers, users`) misses `assistant/`, `dashboard/`, `documents/`, `knowledge/`. Your local Claude Code reads this file for every change | Update first: it steers every future build |
| `README.md` | Outdated | \[Certain\] Title and intro still say "MVP1". Test counts are typed by hand | Rewrite the intro to match the current scope |
| `CHANGELOG.md` | Current | \[Certain\] Updated 5 Dec | Keep |
| `docs/03-Acceptance-Criteria.md` | Current, oversized | \[Certain\] 2,647 lines | Keep as the single source (ADR-0007). Consider splitting it per epic |
| `docs/04-API-Spec.md` + `docs/openapi.yaml` | Current | \[Certain\] `openapi.yaml` is generated from the code | Keep |
| `docs/00-Discovery-and-Problem.md`, `06-Flows`, `07-Screen-Designs` | Current | Updated 1–5 Dec | Keep. Check that `06` covers the renewal and document flows |
| `design-system/northstar/**` | Current | 16 page notes | Keep |
| `docs/mcp/README.md` | Current | — | Keep, and link it from `docs/README` |

**Safe to remove (non-Markdown):**

- `frontend/tsconfig.tsbuildinfo` (tracked build output). Add it to `.gitignore`.
- Optionally, `docs/archive/` (3.4 MB of PNG files from 28 Nov). Git history keeps them.

**Missing documentation:**

- A deployment and runbook guide.
- An environment variable reference, including `ANSWER_PROVIDER`, `ERP_MOCK_FAIL` and `VISIBILITY_MODE`.
- A security model page (roles × visibility × RLS on one page).
- A threat model for the LLM features.
- A data retention and archival policy.

## Dead code

There is little dead code, because removals were done properly in CC-06 and CC-11. The leftovers are one superseded component and a handful of unused exports. I found them by scanning for every top-level symbol defined in `app/` and `frontend/src/` and counting references outside its own definition and outside tests.

| File | Item | Why it looks unused | Evidence | Confidence | Recommendation |
| --- | --- | --- | --- | --- | --- |
| `frontend/src/components/knowledge/AskPanel.tsx` | Whole component, 275 lines | Replaced by `AssistantConversation` (CC-11) | Imported only by `test/AskNorthstar.test.tsx`. `AskNorthstarPage` renders `AssistantConversation` | High | Delete it with its test |
| `frontend/src/api/knowledge.ts` | `queryKnowledge` | Its only caller is `AskPanel` | grep | High | Delete with `AskPanel`. Keep the `RagQueryResponse` type, which the assistant imports |
| `frontend/src/api/reviews.ts:257` | `fetchReviewCycle` | No caller | grep: 1 reference | High | Delete |
| `frontend/src/utils/countries.ts` | `validateCountryInput` | No caller | grep | High | Delete |
| `frontend/src/utils/format.ts` | `formatApproverRole`, `getInitials` | No caller (approvers were replaced by review steps) | grep | High | Delete |
| `frontend/src/utils/navigation.ts` | `resolveViewFromPath` | Superseded by `resolveRouteFromPath` | grep | High | Delete |
| `backend/app/core/enums.py` | `ApprovalStatus`, `AssignableApprovalStatus`, `RenewalCaseStatus` | Their tables (`contract_approvals`, `renewal_cases`) were dropped in migration 0013 | 0 references in app, tests or seed | High | Delete. Old migrations define their own enums inline (verify before deleting) |
| `backend/app/users/service.py:80` | `get_user` | No caller. The router uses the `valid_user_id` dependency | grep | High | Delete |
| `backend/app/core/schemas.py:49` | `ErrorResponse` | Not referenced | grep | Medium | Use it in `responses=` on the routes so OpenAPI documents the error envelope, or delete it |
| `backend/app/knowledge/embed.py:64` | `FakeEmbedder` | Test double living in production code | 26 references, all in tests | Medium | Move it to `tests/fakes.py` |
| `backend/app/**/__pycache__/approver*.pyc` | Compiled modules of deleted files | Source files are gone | Ignored by git | High | Harmless. Clear `__pycache__` folders now and then |

**Duplicate implementations:**

- **\[Certain\] Two document stores.** Contract versions keep their bytes in `contract_version_files` (`core/storage.py`). Managed documents keep theirs in `document_files` (`documents/models.py`). The two have separate upload, extraction and download paths, so every rule (size, sanitizing, audit, chunking) is written twice. Merge them behind one `DocumentStorage` interface after the demo.
- **\[Certain\] Two portfolio summary endpoints.** `/workspace/summary` (tiles) and `/dashboard/summary` (KPIs) compute overlapping counts. Both use the same `visibility_predicate`, so this is duplication, not a security risk.
- **\[Likely\] Two question paths.** `/rag/query` and `/assistant/turn` both answer questions. Keep `/rag/query` only as the API behind the MCP server, and say so in its OpenAPI description.

## API audit

The API is the best part of the system. \[Certain\] It is versioned (`/api/v1`), uses one error envelope, paginates every list (`size` ≤ 100), and enforces optimistic locking (`If-Match` → 428/409) plus idempotency keys. The issues below are design debt, not defects.

| API | Severity | Issue | Evidence | Recommendation |
| --- | --- | --- | --- | --- |
| `POST /auth/login` | High | No rate limiting | See Security | Add `slowapi` |
| `POST /assistant/turn`, `POST /rag/query` | High | No per-user quota on paid LLM calls | See Security | Add a token budget per user per day |
| `POST /notifications/run-reminders` | Medium | A batch job exposed as a button. Reminders fire only when a human clicks it | \[Certain\] No scheduler anywhere in `app/` (no APScheduler, cron or worker) | Run it daily with a scheduler. Keep the endpoint for Admin re-runs only |
| `GET /users` vs `GET /admin/users` | Low | Two user listings with different shapes and access | `auth/router.py`, `users/router.py` | Rename the first to `/users/lookup` returning `{id, name, role}` only |
| `GET /workspace/summary` vs `GET /dashboard/summary` | Low | Overlapping KPIs | See Dead code | Merge into one `/portfolio/summary` after the demo |
| `GET /erp/suppliers/{erp_reference}` | Low (unused) | \[Likely\] Never called by the frontend, which uses only `/erp/suppliers?q=` | grep of `frontend/src/api` | \[Certain\] Not used by Postman or the MCP server either. Remove it, or wire it into the supplier form's ERP re-check |
| `GET /review-cycles/{cycle_id}` | Low (unused) | \[Likely\] The frontend helper exists but is never called. The UI uses `/contracts/{id}/review-cycles/current` | `api/reviews.ts:257` | Keep as a valid resource read, but add a test. \[Certain\] Neither Postman nor the UI calls it |
| `POST /rag/query` | Info | Used by the MCP server only, after the in-app Ask panel was replaced | `mcp_server/client.py` | Tag it "Integration" in OpenAPI |
| Action endpoints (`/submit`, `/resubmit`, `/archive`, `/notice`, `/renewal-decision`) | Info | Verb-style POSTs | `reviews/router.py` | Acceptable for state transitions. Keep the naming consistent |
| Error responses in OpenAPI | Low | 4xx shapes are not declared on routes | `ErrorResponse` unused | Add `responses={409: {"model": ErrorResponse}, …}` |
| Filtering and sorting | Info | Covered on contracts, documents and suppliers. Sort is a free `str` validated in the repository | `contracts/router.py:103–118` | Use a `Literal[...]` enum for `sort` so OpenAPI shows the options |

**Not found** \[Certain\]: endpoints without authentication (except `/auth/login` and `/health`), wrong HTTP methods for reads or writes, or unpaginated collection endpoints.

## Frontend architecture

`WorkspacePage.tsx` has become the whole application. Fixing that one file solves most of the frontend debt. The rest of the structure is sound: \[Certain\] the API layer is split per domain (`src/api/*.ts`), components are grouped by feature, TanStack Query handles server state, Tailwind v4 provides design tokens with dark mode, and there are 135 passing tests.

| Area | Finding | Evidence | Recommendation |
| --- | --- | --- | --- |
| Component size | \[Certain\] God components | `WorkspacePage.tsx` 1,153 lines with 28 `useState`, mixing routing, list filters, paging, the assistant conversation and every maintenance and review modal. `ContractPage.tsx` 833, `CreateContractWizard/index.tsx` 781, `SupplierPage.tsx` 766 | Extract an `AppShell` (layout and route), `useContractListState`, `useAssistantSession` and a `ModalHost`. Aim for under 300 lines per file |
| Routing | \[Certain\] Hand-rolled router | `utils/navigation.ts` maps paths by hand. `App.tsx` swaps in `WorkspacePage` and has no route-level code splitting | Adopt React Router or TanStack Router: route guards, lazy routes, deep links and back-button behaviour come built in |
| Route security | \[Certain\] Adequate | `resolveRouteFromPath` sends non-writers away from `/contracts/new` and non-admins away from `/users`. The API enforces the same rules | Keep the API as the source of truth |
| State management | \[Certain\] Right-sized | TanStack Query for server data, local state for UI. No Redux or Zustand | No change. Move the assistant conversation into a context or hook so it stops re-rendering the workspace |
| Query defaults | \[Certain\] `new QueryClient()` with no options | `main.tsx` | Set `staleTime` (30 s) and `refetchOnWindowFocus: false` for heavy lists |
| Bundle | \[Certain\] One 976 KB JS chunk (269 KB gzip) | `vite build` output. No `lazy` or `Suspense` anywhere. `mammoth` (DOCX preview) is imported statically by `utils/docxPreview.ts` | Load `mammoth` with dynamic `import()` when a DOCX is opened. Lazy-load the Users, Email log, Ask and Documents pages |
| Prop drilling | \[Likely\] Moderate | Contract actions pass several `on*` callbacks from `WorkspacePage` down to `ContractDetail` | Disappears with the `ModalHost` and route split |
| Duplicate code | \[Certain\] Two contract detail surfaces | `ContractDetail` (workspace panel) and `ContractPage` (`/contracts/:id`) render overlapping fields | Keep the full page, make the panel a summary, share field components |
| Quality gates | \[Certain\] Strong | `tsc` strict, ESLint with `jsx-a11y` and `react-hooks`, 0 errors, 0 `eslint-disable` lines | Keep |

## Backend architecture

The layering is clean, but the service layer is not decoupled from the request cycle. Business logic lives in services, while long-running work (text extraction, embeddings, reminders) still runs inside the API process. \[Certain\] Structure: feature packages (`auth`, `contracts`, `suppliers`, `reviews`, `documents`, `knowledge`, `assistant`, `notifications`, `dashboard`, `users`, `workspace`), each with router, service, repository, models and schemas, plus shared `core/`. FastAPI is fully async with SQLAlchemy 2 async and Pydantic v2.

| Area | Finding | Evidence | Recommendation |
| --- | --- | --- | --- |
| Layer separation | \[Certain\] Good | Routers delegate to services. Repositories hold queries. Visibility lives in one place (`visibility_predicate`) | Keep |
| Complex methods | \[Certain\] Four hotspots | radon cyclomatic complexity: `reviews/service.get_review_view` 27, `contracts/service.build_contract_detail` 26, `reviews/service._build_what_changed` 23, `reviews/service.resubmit_cycle` 23. Ruff's C901 at max 10 still passes, because it counts boolean operators differently | Split each into small pure functions with their own tests |
| Module size | \[Certain\] `reviews/service.py` is 2,085 lines | File line counts. Next largest: `contracts/service.py` 705, `suppliers/service.py` 709, `documents/service.py` 660 | Split into `cycle_lifecycle.py`, `step_decisions.py`, `renewal.py`, `review_view.py` |
| Background work | \[Certain\] In-process `BackgroundTasks` for extraction and ingest. No job queue | `documents/router.py:88,221`, `contracts/versions_router.py:53` | Fine for a demo. In production, a crash loses the job silently. Use a durable queue (Postgres-backed, such as `procrastinate`, or Celery/RQ) with retries |
| Scheduling | \[Certain\] None | Reminders run only on a button click | Schedule a daily job |
| Error handling | \[Certain\] Typed `AppError` with codes, and one envelope | `core/exceptions.py` | Log unexpected errors (see Security) |
| Logging and observability | \[Certain\] Minimal | 15 logger calls in 6 files. No request ID, no metrics, no tracing. `/health` returns a static OK without checking the database | Use structured logs with a request ID, a `/health/ready` that pings the database, and OpenTelemetry later |
| Retries | \[Certain\] None on outbound calls | Groq client: one 10 s attempt, then fall back to the rule-based router or an extractive answer | The fallback is the right pattern. Add one retry with jitter |
| Configuration | \[Certain\] Three separate `BaseSettings` classes reading the same `.env` | `core/config.py`, `auth/config.py`, `knowledge/config.py` (and `contracts`, `reviews`) | Acceptable. Add a startup check that rejects default secrets (`replace-with-…`) |
| Dependencies | \[Certain\] Pinned in `requirements.txt` | Test tools (`pytest`, `ruff`, `freezegun`) sit in the same file as runtime packages | Split runtime and dev requirements. `uv.lock` is 3 lines, so it is not in real use: pick `uv` or pip, not both |
| Secrets management | \[Certain\] `.env` files only | See Security | Use a secret store in any shared environment |
| Data protection | \[Certain\] Strong for this stage | Confidential flag, scoped visibility, RLS on chunks, append-only audit, confidential content never sent to the LLM | Add encryption at rest for stored files when they move to object storage |

## Database

The schema is production-grade. The storage strategy is not. \[Certain\] The 18 migrations define 54 foreign keys (35 `RESTRICT`, 19 `CASCADE`, 1 `SET NULL`), 36 CHECK constraints and 19 unique constraints. Partial unique indexes enforce "one approved version" and "one active review cycle". `pg_trgm` GIN indexes cover the search columns, and an HNSW index covers the embeddings. A trigger keeps `audit_events` append-only. The weak points are file bytes stored in the database, two missing indexes, and no retention plan.

| Area | Finding | Evidence | Recommendation |
| --- | --- | --- | --- |
| Normalization | \[Certain\] Good. Reference data uses PostgreSQL enums | `core/enums.py` mirrors the database enums | Enums make adding a value a migration. Acceptable at this size |
| Naming | \[Certain\] Consistent | One naming convention for `ix`, `uq`, `ck`, `fk`, `pk` (`core/database.py`). Only exception: the ADR-0013 file name | Keep |
| Missing index | \[Certain\] `contracts.supplier_id` has no index | No index in migration 0001 or the models. PostgreSQL doesn't index foreign keys automatically | See SQL 1 |
| Missing index | \[Certain\] `audit_events (entity_type, entity_id)` has no index | Supplier activity filters on `AuditEvent.entity_id` (`suppliers/service.py:398`). The only audit index is on `(contract_id, occurred_at)` | See SQL 2 |
| File storage | \[Certain\] PDF and DOCX bytes are stored as BYTEA in two tables | `contract_version_files`, `document_files`, each up to 20 MB | At around 10,000 contracts this means tens of GB in the database, slow backups and memory spikes on download. Move the bytes to object storage (S3, Azure Blob or MinIO) and keep the SHA-256 and the key in Postgres |
| N+1 queries | \[Likely\] Low risk | 42 `selectinload`/`joinedload` uses. The escalation run issues one query per escalation recipient (`notifications/service.py` \~428) | Acceptable: there are few recipients |
| Cascades | \[Certain\] Deliberate | `RESTRICT` protects contracts, suppliers and users. `CASCADE` applies only to child rows | Keep. Never hard-delete: use archive (ADR-0014) |
| Audit | \[Certain\] Append-only, with a trigger | Migration 0001, lines 276–287 | Add monthly partitions before the table grows (SQL 3) |
| Sensitive data | \[Certain\] Contract values and confidential text stored in plain form, with access control through the API and RLS | — | Turn on disk-level encryption at the host. Consider `pgcrypto` only for bank details if they are ever added |
| Archival | \[Certain\] No retention policy | `idempotency_keys` has `expires_at` but no job purges it | Purge expired keys daily (SQL 4). Define retention for audit and email log |
| Connection pool | \[Certain\] SQLAlchemy defaults (5 + 10 overflow) | `core/database.py` | Size the pool to the number of workers. Use PgBouncer if scaling out |

**SQL recommendations** (run them as a new Alembic migration, 0019):

```sql
-- 1. FK index used by supplier filters, Supplier 360 and visibility joins
CREATE INDEX CONCURRENTLY ix_contracts_supplier_id ON northstar.contracts (supplier_id);

-- 2. Entity activity feeds (supplier, user, document)
CREATE INDEX CONCURRENTLY ix_audit_events_entity
  ON northstar.audit_events (entity_type, entity_id, occurred_at DESC);

-- 3. Later: partition audit_events by month (new parent table + attach), e.g.
-- CREATE TABLE northstar.audit_events_y2027m01 PARTITION OF northstar.audit_events
--   FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');

-- 4. Daily housekeeping (scheduled job)
DELETE FROM northstar.idempotency_keys WHERE expires_at < now();
```

`CREATE INDEX CONCURRENTLY` can't run inside a transaction. In Alembic, wrap it in `op.get_context().autocommit_block()`.

## Performance

With the seeded 8 contracts (NS-2026-0001 to 0008) and 8 users, nothing is slow today, so this ranking is about what breaks first as data grows. I measured no response times: the backend couldn't run here.

| Rank | Issue | Layer | Evidence | Fix |
| --- | --- | --- | --- | --- |
| 1 | Embedding and extraction run in the API process | Backend | \[Certain\] `BackgroundTasks` run the FastEmbed ONNX model and pypdf inside the uvicorn worker | Move to a worker process. A 50-document upload will otherwise slow every API call \[Likely\] |
| 2 | File bytes travel through the database and memory | Backend / DB | \[Certain\] `storage.open()` returns the whole BYTEA. Downloads build a full `Response(content=...)` | Use object storage with presigned URLs, or a `StreamingResponse` |
| 3 | Single 976 KB JS bundle | Frontend | \[Certain\] `vite build`: 269 KB gzip, with `mammoth` always loaded | Lazy routes and a dynamic import for `mammoth`. \[Guessing\] First load drops by about 40% |
| 4 | Unindexed `contracts.supplier_id` and audit entity lookups | DB | \[Certain\] See Database | Two indexes |
| 5 | LLM round trips | Backend | \[Certain\] Up to 10 s per Groq call, with a sequential rewrite then answer in `/assistant/turn` | Stream tokens to the UI, and cache the rewrite for repeated follow-ups |
| 6 | Workspace re-renders | Frontend | \[Likely\] 28 state hooks in one page component. The assistant's typing state re-renders the contract list | Split the state (see Frontend). Check with React Profiler |
| 7 | Default React Query freshness | Frontend | \[Certain\] `staleTime` 0, so every focus and mount refetches | Set `staleTime` per query |
| 8 | Dashboard KPIs computed live | Backend | \[Certain\] `dashboard/service.py` aggregates on every request | Fine up to about 10,000 contracts \[Guessing\]. Cache for 60 s after that |

**Memory:** \[Likely\] The FastEmbed model loads once per process (the ONNX `bge-small` file is 64 MB on disk). With multiple uvicorn workers it is loaded several times. Another reason to move it to a worker.

## Feature audit

The feature set is wide for one week. The AI layer (RAG, MCP, assistant) is the least necessary part to keep and the most expensive to run. The core that procurement needs (records, dates, reviews, renewals) is the strongest part. Usage indications are inferred from the seed data and the demo walkthrough, because there are no real users.

| Feature | Business value | Completeness | Maintenance burden | Code size (main files) | Decision | Justification |
| --- | --- | --- | --- | --- | --- | --- |
| Contract records, edit rules, versions | Very high | \[Certain\] Complete: wizard, resume, edit rules after approval, immutable versions, SHA-256 | Medium | `contracts/` about 2,860 lines | **Keep** | The core of the product, well tested |
| Unified review cycle (approval, amendment, renewal) | Very high | \[Certain\] Sequential steps, delegation, return/resubmit, version-bound decisions | High | `reviews/service.py` 2,085 lines | **Improve** | Right model (ADR-0012). Split the module and reduce complexity |
| Notice deadlines, buckets, renewal alerts | Very high | \[Certain\] Buckets and 90/60/30 alerts work, but only when someone clicks Run reminders | Low | `notifications/service.py` 558 lines | **Improve** | Without a scheduler, alerts are not real |
| Supplier lifecycle, risk, Supplier 360 | High | \[Certain\] Built (CC-07) | Medium | `suppliers/service.py` 709 lines | **Keep** | Blocks renewals for blocked suppliers, which is a real control |
| Simulated ERP lookup | Medium | \[Certain\] Mock adapter over a JSON file | Low | `suppliers/erp.py` 109 lines | **Keep** | The protocol boundary is right for a real adapter later |
| Document management (attachments, compliance, library) | High | \[Certain\] Upload, version, archive, extract | High (second storage path) | `documents/` about 1,980 lines | **Merge** | Merge with contract version storage into one document subsystem |
| Confidential contracts and scoped visibility | Very high | \[Certain\] Complete, tested, with RLS on chunks | Medium | `visibility_predicate` + migration 0017 | **Keep** | A differentiator for legal and HR contracts |
| Audit trail | Very high | \[Certain\] Append-only, failed permissions logged | Low | `core/audit.py` 352 lines | **Keep** | Compliance foundation |
| Notifications and simulated email log | Medium | \[Certain\] In-app bell plus an email log page | Medium | — | **Simplify** | Keep the bell. The email log page is a demo aid: hide it behind Admin |
| Portfolio overview dashboard | Medium | \[Certain\] Phase 1 only. Overlaps with workspace tiles | Low | `dashboard/` about 110 lines | **Merge** | One summary endpoint for both |
| RAG clause search (`/rag/query`) | Medium | \[Certain\] Hybrid retrieval, citations, RLS | High (model cache, ingest, Groq) | `knowledge/` about 1,300 lines | **Keep (for MCP)** | Real value for clause questions, but heavy to run |
| Northstar Assistant chatbot | Low to medium | \[Certain\] Read-only tools, follow-ups, rule-based fallback | High | `assistant/` about 1,000 lines + 700 UI | **Simplify** | Overlaps RAG and search. After the demo, fold it into one Ask experience |
| Ask panel (CC-10 UI) | None now | Superseded | — | 275 lines | **Remove** | Dead (see Dead code) |
| MCP server | Medium (power users, future agents) | \[Certain\] 5 read tools plus a confirm-gated `start_renewal` | Low | `mcp_server/` 337 lines | **Keep** | Small, uses the REST API, and audited |
| CSV export, amendment register | Medium | \[Certain\] Complete, capped at 5,000 rows, formula-safe | Low | — | **Keep** | Cheap and useful |
| User management (Admin) | Needed until SSO | \[Certain\] Complete | Low | `users/` | **Deprecate later** | Replace with SSO and SCIM in production |

## Product review

Northstar is a contract repository with reviews and renewal control, not yet a CLM. It manages contracts after they are drafted. Commercial CLMs win on the part before signature (authoring, negotiation, signing), and Northstar has none of it. That is a fine scope for a procurement pilot, as long as the pitch says so.

### Lifecycle coverage

| Stage | Northstar today | Evidence | Gap |
| --- | --- | --- | --- |
| Request and intake | Partial | \[Certain\] A Procurement-only wizard. Business owners cannot submit a request | A request form for business owners |
| Authoring and templates | None | \[Certain\] The library stores template files only | Clause library, template generation |
| Negotiation and redlining | None | \[Certain\] Version compare is backlog (`docs/10`) | Redline compare, comment rounds |
| Approval | Strong | \[Certain\] Role-based sequential reviews, thresholds (Finance > threshold, Security for IT), delegation, no self-approval | Parallel quorum (backlog) |
| Signature | None | \[Certain\] A signed copy is uploaded by hand | E-signature (DocuSign or Adobe), even simulated |
| Storage and search | Strong | \[Certain\] Versions, SHA-256, trigram search, clause RAG with citations | OCR for scanned PDFs (backlog) |
| Renewals and expiry | Strong logic, weak trigger | \[Certain\] Notice deadlines, 90/60/30 alerts, renewal cycle, notice proof | Scheduler; auto-renew handling at scale |
| Obligations | None | \[Certain\] Backlog | Obligation extraction and tracking |
| Reporting | Basic | \[Certain\] Dashboard Phase 1, CSV export | Saved reports, trends, cycle times |
| Compliance | Good foundation | \[Certain\] Audit, supplier compliance documents with expiry, confidentiality | Certificate and insurance tracking, retention policy |

### Compared with commercial CLMs

&#91;Likely\] This comparison is conceptual, from general product knowledge. I did not check vendor sites for current feature lists.

| Capability | Ironclad | DocuSign CLM | Agiloft | ContractWorks | Icertis | Northstar |
| --- | --- | --- | --- | --- | --- | --- |
| Self-service intake | Yes | Yes | Yes | Limited | Yes | No |
| Template and clause authoring | Yes | Yes | Yes | No | Yes | No |
| Redlining and negotiation | Yes | Yes | Yes | No | Yes | No |
| Native e-signature | Integrations | Yes (core) | Integrations | Yes | Integrations | No |
| AI metadata extraction from uploads | Yes | Yes | Yes | Limited | Yes | No (search only) |
| Approval workflow designer | Yes (no-code) | Yes | Yes (highly configurable) | Basic | Yes | Hard-coded rules |
| Renewal alerts | Yes | Yes | Yes | Yes (its core) | Yes | Yes (manual trigger) |
| Obligation management | Partial | Partial | Yes | No | Yes (strong) | No |
| Row-level confidentiality | Yes | Yes | Yes | Folder-based | Yes | Yes (RLS) |
| Audit trail | Yes | Yes | Yes | Yes | Yes | Yes (append-only) |
| ERP / CRM integrations | Yes | Yes | Yes | Limited | Yes (SAP-heavy) | Simulated |
| SSO / SCIM | Yes | Yes | Yes | Yes | Yes | No |

### Opportunities

- **Fastest credibility gain: AI field extraction on upload.** You already extract text and embed it. Proposing `notice_period`, `end_date`, `auto_renewal` and `value` from the PDF (for a human to confirm) is the step Ironclad and Icertis sell hardest. \[Guessing\] It is about a week of work on top of CC-10.
- **Differentiator to keep: procurement controls.** Supplier blocking stops renewals, renewals are version-bound, the notice proof is recorded. That fits a Private Capital / Securities Services buyer better than a generic CLM does.
- **Do not chase:** redlining and native authoring. They are heavy, and buyers who need them buy Ironclad. Integrate with Word and DocuSign instead.

## UI/UX

I could not look at the running UI: nothing answered at `127.0.0.1:5173`. Everything here is read from the code. A 20-minute walkthrough with a business user would tell you more than this section. On the code alone, accessibility is above average and mobile is the weak spot.

| Area | Rating | Evidence (page or file) | Recommendation |
| --- | --- | --- | --- |
| Navigation and information architecture | Good | \[Certain\] Collapsible sidebar (`layout/Sidebar.tsx`) with Overview, Workspace, Ask, Contract Creation, Suppliers, Documents, Email log, Users. Deep links `/contracts/:id`, `/suppliers/:id` | Merge Ask with the assistant launcher (two entry points to one feature). Move Email log under Admin |
| Workflow friction | Medium | \[Certain\] Contract creation takes 3 steps (`CreateContractWizard/`) with resume and Back. Reviews happen in modals (`ReviewPanelModal`, `OpenCycleModal`, `ResubmitCycleModal`, `AssignStepsModal`, `DelegateStepModal`) | \[Likely\] Five review modals means many clicks for an approver. Give reviewers a dedicated "My reviews" queue page |
| Learnability | Medium | \[Likely\] Status chips and badges carry meaning (Setup incomplete, Unverified, Renewal open, lock icons) | Add tooltips and an empty-state explanation on first use |
| Accessibility | Good | \[Certain\] 377 `aria-*` attributes. `eslint-plugin-jsx-a11y` passes. `ModalShell` traps focus and returns it on close | Run axe on every page. Check that sortable headers announce their state |
| Contrast | Good | \[Certain\] Muted text `#52525b` on `#fafafa` is about 7.4:1, and `#a1a1aa` on `#0a0a0a` about 7.7:1 (`index.css`). Both pass WCAG AA | Keep the tokens. Check the colours of status chips |
| Keyboard | Likely good | \[Likely\] Native buttons and inputs. `SearchableSelect.tsx` (396 lines) is custom | Test arrow, Enter and Escape on `SearchableSelect` |
| Visual consistency | Good | \[Certain\] One token set (`design-system/northstar/MASTER.md` plus 15 page notes), monochrome palette, lucide icons | Keep |
| Forms | Good | \[Certain\] Field-level errors (`common/FieldError.tsx`, `utils/validation.ts`). Server errors show by field from the error envelope | Show the edit rules (amendment required) before submit, not after a 422 |
| Tables | Good | \[Certain\] Filters (`ContractListFilters.tsx`, 487 lines), sort, `PaginationBar`, CSV export | Save the user's filter set per user |
| Responsiveness and mobile | Weak | \[Certain\] Only 73 `sm:`/`md:`/`lg:`/`xl:` classes across all `.tsx` files, for a 1,150-line workspace with a side panel | \[Likely\] Hard to use on a phone. Approvers often decide on mobile, so make the review screen responsive first |
| Professional look | Likely good | \[Guessing\] A shadcn-like neutral style | Confirm with screenshots after the demo |

## Scores

Scored twice, because one number hides the real story: as a Week 8 MVP it averages about 8.5; against a production bar it averages 6. The production bar means multi-user, deployed, holding real contract data.

| Category | Production | MVP | Main reason for the production score |
| --- | --- | --- | --- |
| Architecture | 7/10 | 9/10 | Clean feature packages; background work and file storage are tied to the API process |
| Code Quality | 7/10 | 9/10 | Lint, types and tests are clean; four functions with complexity above 20; god components |
| Security | 5/10 | 8/10 | Excellent access control and RLS; leaked key, no rate limiting, no security headers |
| Maintainability | 6/10 | 8/10 | Good tests; a 2,085-line service; docs drifting from code |
| Performance | 6/10 | 8/10 | Fine at seed scale; 976 KB bundle, in-process embedding |
| Documentation | 6/10 | 9/10 | Unusually thorough (ADRs, ACs, specs); several core docs now wrong |
| Database Design | 8/10 | 9/10 | Strong constraints and indexes; BYTEA files, 2 missing indexes |
| API Design | 8/10 | 9/10 | Versioned, consistent, locking and idempotency; quotas missing |
| UI/UX | 6/10 | 8/10 | Accessible and consistent; weak on mobile, modal-heavy reviews. \[Guessing\] Not seen running |
| Feature Completeness | 6/10 | 9/10 | Post-signature lifecycle covered; no intake, authoring, signature or obligations |
| Scalability | 4/10 | 7/10 | Single process, no queue, files in Postgres, no horizontal scale story |
| Production Readiness | 3/10 | n/a | No CI, no container, no deployment, no monitoring, no SSO, no backups plan |

## Roadmap

Only one item belongs before the demo: rotating the key. Everything else starts after 6 Dec.

### Critical (must fix before any shared or production use)

| Recommendation | Severity | Effort | Business impact |
| --- | --- | --- | --- |
| Revoke and rotate the Groq key. Add a `gitleaks` pre-commit hook | Critical | Small | High |
| Rate-limit login and the LLM endpoints. Add a per-user daily token budget | High | Small | High |
| Log unhandled exceptions with a request ID. Add `/health/ready` with a database ping | High | Small | High |
| Move CORS origins and run commands into config. Add a Dockerfile and `docker-compose` (api, web, postgres + pgvector) | High | Medium | High |
| CI pipeline (GitHub Actions): ruff, pytest against a Postgres service, tsc, eslint, vitest, build, gitleaks | High | Medium | High |
| Schedule the daily reminder and escalation run | High | Small | High |
| Security headers (CSP, HSTS, frame-ancestors) | Medium | Small | Medium |

### High priority (next sprint)

| Recommendation | Severity | Effort | Business impact |
| --- | --- | --- | --- |
| Bring `CLAUDE.md`, PRD, data model, solution design and the docs/ADR indexes up to CC-13 | High | Small | Medium |
| Migration 0019: `ix_contracts_supplier_id`, `ix_audit_events_entity` | Medium | Small | Medium |
| Split `WorkspacePage` (AppShell, ModalHost, hooks) and adopt a router with lazy routes. Dynamic-import `mammoth` | Medium | Medium | Medium |
| Split `reviews/service.py` and bring the four complex functions down | Medium | Medium | Medium |
| Delete the dead code listed in Dead code | Low | Small | Low |
| Move extraction and embedding to a durable job queue | High | Medium | High |

### Medium priority

| Recommendation | Severity | Effort | Business impact |
| --- | --- | --- | --- |
| Move file bytes to object storage and merge the two document stores | Medium | Large | High |
| AI-proposed contract fields on upload, confirmed by a human | Medium | Medium | High |
| Simulated e-signature step (as decided on 1 Dec), then a DocuSign adapter | Medium | Medium | High |
| Business-owner request intake form | Medium | Medium | High |
| A "My reviews" queue page and a responsive review screen | Medium | Medium | Medium |
| Merge `/workspace/summary` and `/dashboard/summary`, and the Ask panel with the assistant | Low | Small | Low |

### Nice to have

| Recommendation | Severity | Effort | Business impact |
| --- | --- | --- | --- |
| SSO (OIDC) and SCIM, replacing local passwords | Medium | Large | High |
| Obligation tracking, certificate and insurance dates | Low | Large | Medium |
| Audit log partitioning and retention jobs | Low | Medium | Low |
| OpenTelemetry tracing and a metrics dashboard | Low | Medium | Medium |
| Streaming assistant answers | Low | Small | Low |

## Executive summary

Northstar is a well-engineered post-signature contract control system with no route to production. The gap is operations (CI, deployment, secrets, scheduling, observability), not code quality.

### Top 10 strengths

1. One visibility predicate enforced everywhere, with 404 for anything a user can't see, plus confidential contracts.
2. Row-level security on RAG chunks under a non-owner database role. Confidential text never goes to the LLM.
3. Optimistic locking (`If-Match`) and idempotency keys on writes.
4. An append-only audit trail that also records failed permission attempts.
5. Strong schema integrity: 54 foreign keys, 36 CHECK constraints, partial unique indexes.
6. A unified review cycle model covering approval, amendment and renewal, with no self-approval.
7. Clean feature-package backend, fully async.
8. A green test suite on the frontend (135 tests) and an extensive backend suite (169 test functions), named after AC IDs.
9. A decision trail: 19 ADRs, 11 specs and a single source for the 2,600-line acceptance criteria.
10. Graceful degradation: Groq falls back to the rule-based router or an extractive answer, and ERP outages are simulated.

### Top 10 weaknesses

1. A live API key in git history, still in use.
2. No CI, no container, a Windows-only run config.
3. No rate limiting on login or on the paid LLM endpoints.
4. Reminders need a manual click, so alerts are not automatic.
5. Errors are swallowed without logs. No observability.
6. File bytes are stored in Postgres, in two parallel stores.
7. Extraction and embedding run inside the API process.
8. The PRD, data model, solution design and `CLAUDE.md` describe an older system.
9. God modules: `reviews/service.py` (2,085 lines), `WorkspacePage.tsx` (1,153 lines).
10. No pre-signature lifecycle (intake, authoring, signature).

### Technical debt

About 3 to 4 developer-weeks \[Guessing\]. One third is operations (CI, Docker, config, scheduler, logging). One third is decomposition (review service, workspace page, router). One third is storage and the job queue. The dead code is under 500 lines.

### Security risk

One Critical issue (the leaked key) and three High (login brute force, LLM cost abuse, blind error handling). There are no injection, IDOR or broken-authorization findings. That is unusual and to your credit.

### Product risk

The main risk is positioning. Demoed as a "CLM", it invites comparison with Ironclad and loses on authoring and signature. Demoed as "procurement contract control for regulated finance", it wins on confidentiality, audit and renewal discipline. The second risk is the AI features. Three question paths (search, RAG, assistant) look impressive but cost more to maintain than the core workflow.

### Next 90 days

| Window | Focus | Done when |
| --- | --- | --- |
| Days 1–10 | Critical items: rotate the key, rate limits, logging, config, Docker, CI, scheduler | `docker compose up` runs everything; CI is green on every push |
| Days 11–30 | Docs brought up to CC-13; indexes; dead code removed; `WorkspacePage` and `reviews/service` split | No file over 800 lines; docs match migration head |
| Days 31–60 | Job queue; object storage; merged document subsystem | Uploads don't block the API; database size is independent of file volume |
| Days 61–90 | Pilot features: AI-proposed fields, simulated e-signature, intake form, "My reviews" queue, SSO spike | A pilot with 5–10 real users on non-confidential contracts |

### Answers

- **Is this product production ready?** No. The production readiness score is 3/10, held down by operations, not by the code.
- **Would you deploy it today?** Not to production. I would demo it tomorrow after rotating the key, and I'd run a closed pilot in about 4 weeks once the Critical list is done.
- **What are the biggest risks?** The leaked key, unlimited LLM spend, an alert system that only fires when someone clicks a button, and docs that now mislead your own coding agent.
- **What should be removed immediately?** The live key, by revoking it. After the demo: `AskPanel.tsx` with its test, `queryKnowledge`, the unused enums and helpers, and the tracked `tsconfig.tsbuildinfo`.
- **What should be improved first?** Operations: CI, a container, config, scheduling, logging. Every other improvement is cheaper and safer once CI exists.

### Top 5 priorities as CTO

1. Secrets hygiene now: rotate the key, scan with gitleaks, reject default secrets at startup.
2. A reproducible build and deploy: Docker Compose plus GitHub Actions, with the backend tests running against real Postgres.
3. Make alerts real: a scheduled reminder job, plus monitoring that tells you when it didn't run.
4. Separate the request path from heavy work: a job queue for extraction and embedding, and object storage for files.
5. Narrow the product story to post-signature control, then add the one AI feature buyers pay for (proposed fields on upload) and fold the three question features into one.
