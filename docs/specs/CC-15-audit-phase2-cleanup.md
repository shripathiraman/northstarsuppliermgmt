# CC-15 – Audit Phase 2 cleanup: docs, indexes, dead code, user lookup

> **Status:** Built (5 Dec 2026). Approved (5 Dec 2026) – product owner approved D1–D8 in chat, including migration 0019 (D1), the `/users/lookup` shape change (D3) and deleting `AskNorthstar.test.tsx` (D4); Q1–Q3 answered (§8).
>
> **Source:** `docs/Northstar CLM – Repository Audit (5 Dec 2026).md` (Documentation cleanup, Dead code, API audit, Database, Roadmap "High priority"), plus the `GET /users` change deferred from CC-14.
> **Follows:** [CC-14](CC-14-production-hardening.md) (audit Phase 1). Phase 2 has three specs, approved on 5 Dec 2026: **CC-15** (this one, cleanup), **CC-16** (split `WorkspacePage` and adopt React Router; split `reviews/service.py`), **CC-17** (in-house Postgres job queue for extraction and embedding).
> **Branch:** `feature/cc-15-audit-phase2-cleanup`, stacked on `feature/cc-14-production-hardening` (not merged to `main` yet).

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Done | `b2e7c39` | Spec approved; audit report committed (its quoted key prefix `gsk_1hBx…` is too short for the gitleaks Groq rule) |
| T1 | Done | `567e909` | AC-24.21 red (3 failed), then green; `upgrade` → `downgrade -1` → `upgrade` checked |
| T2 | Done | `4b3e72a` | AC-11.16/11.17 and the AC-16.42 label red first; Postman never called `/users`, so no change there |
| T3 | Done | `04b9f33` | No migration imports the removed enums; `FakeEmbedder` now in `tests/fakes.py` (only tests used it) |
| T4 | Done | `30aeddd` | AC-24.22 red (5 failed), then green. See deviations |
| T5 | Done | `7106908` | Also removed `RagQueryRequest` (unused once `queryKnowledge` went). Bundle unchanged at 976 kB |
| T6 | Done | `b30f301` | Link check: no broken relative links except a pre-existing `img/screens/<file>` placeholder in 07 |
| T7 | Done | `docs(CC-15 T7)` commit | 03, 09, 10, CHANGELOG, README counts, CLAUDE.md layout, this status |

**Deviations from this spec**
- D5 / T4: the error statuses are added to the **generated OpenAPI document**, not passed as `responses=` per router. FastAPI 0.165 keeps included routers as `_IncludedRouter` objects and turns `responses=` into schemas when a route is created, so per-route changes after mounting do not reach the document. Deriving the statuses from the document (security, path parameters, `If-Match` / `Idempotency-Key` headers, input) avoids FastAPI internals and is more precise than one map per router. Login declares its own 401. FastAPI's `HTTPValidationError`, which the API never returns, is removed from the components.
- T2: `fetchUsers` was renamed `fetchUserLookup` with a new `UserLookup` type; components that only use the lookup (`ContractListFilters`, `Step3ApproversReview`) take `UserLookup` now.
- T6: priority and size of US-13 to US-24 in `02` are left as "–", because they were never set and are the product owner's call.
- The CC-15 runs used the local development database. A clean-database run happens in CI.

**Verification** (5 Dec 2026)
- `ruff check app tests seed.py scripts mcp_server` ✅ · `pytest` ✅ **245 passed** (235 + 10) · OpenAPI drift ✅ none · `npm run typecheck` ✅ · `npm run lint` ✅ · `npm test` ✅ **133 passed** / 23 files (−2 deleted with `AskPanel`) · `npm run build` ✅.
- gitleaks was not run locally (not on PATH); the CI job still fails on the one expected finding until CC-14 T1 (key revocation) is done.

## 1. Why

The audit found that the code is ahead of its own documentation and still carries some leftovers from earlier change sets:

- **Docs drift.** The PRD, user stories, data model and solution design stopped at 29 Nov (MVP1, migrations `0001`–`0008`, an `approvers` router and a `contract_approvals` table that migration 0013 removed). `docs/README.md` links only CC-01–03 and CC-14. The ADR index skips 0013 and 0014, and the 0013 file breaks the naming pattern. CC-07 still says "Draft" although it is built. CC-04 is superseded but sits next to the live specs. The root README still says "MVP1". `docs/06-Flows.md` has no flow for the supplier lifecycle, RAG/MCP, the assistant or the dashboard. CC-14 T11 fixed `CLAUDE.md`, 04, 09, 10 and 11, but not these.
- **Two missing indexes.** `contracts.supplier_id` (a foreign key; PostgreSQL does not index those automatically) and `audit_events (entity_type, entity_id)`, used by the Supplier 360 activity feed.
- **Dead code.** `AskPanel` (275 lines, replaced by `AssistantConversation` in CC-11) and its test, about 8 unused helpers and enums, a test double (`FakeEmbedder`) in production code, and an unused `ErrorResponse` schema.
- **Staff directory exposure.** `GET /users` returns every active user's email to any signed-in user. The CC-14 approval deferred the fix to Phase 2.

## 2. Scope

| ID | Item | In |
|---|---|---|
| S1 | Migration `0019`: `ix_contracts_supplier_id`, `ix_audit_events_entity` | ✅ |
| S2 | `GET /users` → `GET /users/lookup` without email (D3) | ✅ |
| S3 | Error envelope declared in OpenAPI through `ErrorResponse` (D5) | ✅ |
| S4 | Dead code removal, frontend and backend (D4, D6) | ✅ |
| S5 | Docs: PRD, 02, 05, 06, 08, root README, docs and ADR indexes, CC-04 archived, CC-07 status | ✅ |
| S6 | Commit the audit report to `docs/` as the source of CC-14 to CC-17 | ✅ |

**Out of scope (deferred):**
- Splitting `WorkspacePage`, a router, lazy routes, dynamic `mammoth` import → CC-16.
- Splitting `reviews/service.py` and lowering the four complexity hotspots → CC-16.
- The job queue → CC-17.
- Merging `/workspace/summary` and `/dashboard/summary`, merging the two document stores, object storage → audit medium priority, later.
- Removing `GET /erp/suppliers/{erp_reference}` (unused) and `GET /review-cycles/{cycle_id}` → kept as valid resource reads. Revisit when the ERP adapter becomes real.
- A `Literal[...]` type for `sort` query params → CC-16, when the routers change anyway.
- Generating test counts from CI instead of typing them → later. Counts stay hand-typed and are checked in T7.
- Audit log partitioning and retention jobs → audit "Nice to have".
- The simulated e-signature step itself (Q1 → B) → its own spec. CC-15 only records it as planned in `docs/10`.

## 3. Decisions (to be approved)

- **D1 Indexes are built `CONCURRENTLY`** in migration `0019_contract_supplier_and_audit_entity_indexes.py`, inside `op.get_context().autocommit_block()`. The downgrade drops them `CONCURRENTLY`. The SQLAlchemy models declare the same `Index(...)` so models and schema match. `ix_audit_events_entity` is `(entity_type, entity_id, occurred_at DESC)`.
- **D2 No change to `visibility_predicate`, audit rules or concurrency rules.** The indexes only speed up existing queries.
- **D3 User lookup.** `GET /api/v1/users` is replaced by `GET /api/v1/users/lookup?role=` and returns `[{id, full_name, role, department}]`. It no longer returns `email`. It is still open to every signed-in user, because owner, step and delegate pickers need it for every write role. The old path is removed, not kept as an alias: the only callers are this frontend, the Postman collection and `test_users_admin.py`. `DelegateStepModal` shows `full_name (department)` instead of `full_name (email)`. `GET /auth/me` keeps `UserSummary` with email. *Breaking change to an API response shape: CLAUDE.md requires approval.*
- **D4 Deleting a test.** `frontend/src/test/AskNorthstar.test.tsx` (2 tests: AC-20.1 and AC-20.3, UI half) goes with `AskPanel`. In `docs/03` the UI parts of AC-20.1 and AC-20.3 are marked "UI superseded by US-22 (CC-11)". Their API parts stay covered by the backend RAG tests. *Deleting a test: CLAUDE.md requires approval.* See Q2.
- **D5 `ErrorResponse` is used, not deleted.** One shared `ERROR_RESPONSES` map (400, 401, 403, 404, 409, 422, 428, 429) is passed as `responses=` when each router is included in `main.py`. `docs/openapi.yaml` is regenerated. Response bodies do not change.
- **D6 `FakeEmbedder` moves to `backend/tests/fakes.py`.** If the seed script or `ANSWER_PROVIDER`/embedder settings use it outside tests, it stays and the audit finding is closed as "used". T3 checks this first.
- **D7 CC-04 moves to `docs/archive/specs/`**, and every link to it is updated. The archived PNGs in `docs/archive/` stay (the audit marked them optional).
- **D8 Docs are rewritten to describe the system at CC-14**, not to replay its history. The decision trail stays in the ADRs, specs and CHANGELOG. ER and component diagrams are Mermaid, drawn from the models and `main.py` routers.

## 4. Tasks

| ID | Task | Test first |
|---|---|---|
| T0 | Commit this spec, approved, plus the audit report (S6) | – |
| T1 | Migration 0019 and model `Index` declarations (D1) | `test_schema_indexes.py` AC-24.21: both indexes exist after `alembic upgrade head`. Also `upgrade` → `downgrade -1` → `upgrade` |
| T2 | `/users/lookup` (D3): backend route and schema, `fetchUsers` → `fetchUserLookup`, 5 callers, `DelegateStepModal` label, Postman, OpenAPI, 04 | AC-11.16, AC-11.17 in `test_users_admin.py` (red first); frontend `DelegateStepModal` test for the label |
| T3 | Backend dead code: `ApprovalStatus`, `AssignableApprovalStatus`, `RenewalCaseStatus`, `users/service.get_user`, move `FakeEmbedder` (D6). Check that old migrations define their enums inline | Full pytest green, ruff clean |
| T4 | `ERROR_RESPONSES` on routers (D5) and regenerated `openapi.yaml` | AC-24.22: the OpenAPI document declares the error envelope on a sample of routes (contracts PATCH 409/428, login 429) |
| T5 | Frontend dead code: `AskPanel`, its test (D4), `queryKnowledge` (keep `RagQueryResponse`), `fetchReviewCycle`, `validateCountryInput`, `formatApproverRole`, `getInitials`, `resolveViewFromPath`, plus anything that becomes unused as a result (e.g. `ApproverRole` only if nothing else imports it) | typecheck, lint, vitest, build green. Bundle size noted |
| T6 | Docs (S5, D7, D8): `01-PRD`, `02-User-Stories` (index US-11–US-24 and link to 03), `05-Data-Model` (migrations 0001–0019, ER with `review_*`, `documents*`, `document_chunks`, `notifications`, `email_log`), `06-Flows` (supplier lifecycle, RAG/MCP, assistant turn, daily job), `08-Solution-Design` (component diagram), root README intro, `docs/README.md` points to `specs/README.md`, ADR index (0013, 0014; rename `ADR-0013-…` → `0013-…`), CC-07 status, archive CC-04, `docs/10` e-signature row → planned (Q1) | Link check: no broken relative links in `docs/` and the root `.md` files (small script, run once, not committed) |
| T7 | `docs/03` (AC-11.16–11.17, AC-24.21–24.22, AC-20.1/20.3 notes, matrix), 09, CHANGELOG, README counts, delivery status | – |

## 5. Acceptance criteria to add

- **AC-11.16 [API]** `GET /users/lookup` returns active users as `{id, full_name, role, department}`, sorted by name, optionally filtered by `role`. It never contains `email`. Inactive users are excluded.
- **AC-11.17 [API]** `GET /users` no longer exists (404). `GET /users/lookup` without a token returns 401.
- **AC-24.21 [DB]** After `alembic upgrade head`, `ix_contracts_supplier_id` and `ix_audit_events_entity` exist in schema `northstar`. Downgrading one step removes them.
- **AC-24.22 [API]** The generated OpenAPI document declares the error envelope (`ErrorResponse`) for 401, 403, 404, 409, 422, 428 and 429 on the routes that can return them.

## 6. Tests and definition of done

- Backend: `..\.venv\Scripts\ruff.exe check app tests seed.py scripts mcp_server` · `..\.venv\Scripts\alembic.exe upgrade head` · `downgrade -1` · `upgrade head` · `..\.venv\Scripts\python.exe -m pytest -v` (235 now; expect +4 or so).
- Frontend: `npm run typecheck` · `npm run lint` · `npm test` (135 now, −2 for `AskNorthstar.test.tsx`, + the delegate label test) · `npm run build`.
- `scripts\export_openapi.py` and no OpenAPI drift. The Postman collection uses `/users/lookup`.
- CI on the branch: backend and frontend jobs green. The gitleaks job stays red until CC-14 T1 (key revocation) is done. That is expected and not a CC-15 failure.
- Docs per the CLAUDE.md definition of done: 03, 04, 05, 06, 08, 09, CHANGELOG, README.

## 7. Guardrails

- No behaviour change apart from `/users/lookup`. No change to `visibility_predicate`, audit or concurrency rules.
- Stop and ask if a "dead" symbol turns out to have a caller (seed, scripts, MCP server, tests other than its own).
- Stop and ask if removing `email` from the lookup breaks a screen that really needs it (e.g. two users with the same name and no department).
- Do not touch `WorkspacePage` beyond the `fetchUsers` call. Its split is CC-16.
- One commit per task: `feat(CC-15 Tn): …`, `refactor(…)`, `docs(…)`.

## 8. Open questions (answered by the product owner, 5 Dec 2026)

- **Q1 E-signature → B.** A simulated e-signature step is wanted. It is new behaviour and gets its own spec later, not CC-15. In T6, `docs/10` moves "E-signature service" from "not built" to "Planned – simulated signing step, own spec (after CC-17)". No code in CC-15.
- **Q2 AC-20.1 / AC-20.3 UI → A.** Delete `AskPanel` and its test. Mark the UI parts of AC-20.1 and AC-20.3 as superseded by US-22 (D4 confirmed).
- **Q3 Lookup email → A.** Drop email from the lookup. The delegate picker shows `full_name (department)` (D3 confirmed).
