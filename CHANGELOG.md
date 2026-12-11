# Changelog

All notable changes to this project are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The project has no version tags yet,
so each entry is named after the change set (spec or review item) and dated from `git log`.

## [Unreleased] – CC-18 Supplier values and review queue – 2026-12-11

Spec: [docs/specs/CC-18-supplier-values-and-review-queue.md](docs/specs/CC-18-supplier-values-and-review-queue.md).

### Added
- My reviews queue at `/my-reviews`, using the existing visibility-safe Awaiting me filter and returning to the queue from contract detail.

### Changed
- Supplier 360 Active value now uses the same live-contract rule as Portfolio overview.
- Overview KPI headings wrap instead of truncating; the six-card layout starts at 2xl.
- Supplier register columns use compact widths and keep narrow-screen scrolling inside the table region.
- Added CC-18 acceptance criteria and updated screen, flow, and solution design documentation. Regression tests and responsive checks remain pending.

## [Unreleased] – CC-15 Audit Phase 2 cleanup – 2026-12-05

Spec: [docs/specs/CC-15-audit-phase2-cleanup.md](docs/specs/CC-15-audit-phase2-cleanup.md) · Source: [docs/Northstar CLM – Repository Audit (5 Dec 2026).md](docs/Northstar%20CLM%20%E2%80%93%20Repository%20Audit%20%285%20Dec%202026%29.md)

### Added
- Migration `0019`: indexes `ix_contracts_supplier_id` and `ix_audit_events_entity`, built `CONCURRENTLY` (`AC-24.21`).
- OpenAPI declares the `ErrorResponse` envelope on every operation (`core/openapi_errors.py`, `AC-24.22`).
- Spec index in `docs/specs/README.md`; flows F15–F18 (supplier lifecycle, RAG/MCP, assistant turn, daily job); US-13 to US-24 index in `02`.

### Changed
- **Breaking:** `GET /users` is now `GET /users/lookup` and returns `{id, full_name, role, department}` without email; the delegate picker shows the department (`AC-11.16`, `11.17`).
- PRD (v2.0), data model, solution design, README intro, docs and ADR indexes describe the system at CC-15; ADR-0013 renamed to `0013-supplier-lifecycle-and-blocking-rules.md`; CC-07 status Built.
- `docs/10`: a simulated e-signature step is planned (own spec after CC-17).
- `FakeEmbedder` moved from `app/knowledge/embed.py` to `backend/tests/fakes.py`.

### Removed
- Frontend: `AskPanel` and `AskNorthstar.test.tsx` (replaced by the assistant in CC-11; AC-20.1/20.3 UI half now under US-22), `queryKnowledge`, `RagQueryRequest`, `fetchReviewCycle`, `validateCountryInput`, `formatApproverRole`, `getInitials`, `resolveViewFromPath`.
- Backend: `ApprovalStatus`, `AssignableApprovalStatus`, `RenewalCaseStatus` (tables dropped in `0013`), `users.service.get_user`.
- CC-04 moved to `docs/archive/specs/`.

## [Unreleased] – CC-14 Production hardening (audit Phase 1) – 2026-12-05

Spec: [docs/specs/CC-14-production-hardening.md](docs/specs/CC-14-production-hardening.md) · [ADR-0020](docs/adr/0020-operational-hardening.md) · Runbook: [docs/11-Environment-and-Runbook.md](docs/11-Environment-and-Runbook.md).

### Added
- CI (`.github/workflows/ci.yml`): ruff, clean-database migrate + seed + pytest, OpenAPI drift check, typecheck, lint, vitest, build, and a gitleaks scan of the full history.
- Docker: `backend/Dockerfile`, `frontend/Dockerfile` (nginx with the SPA CSP, same-origin API proxy), `docker-compose.yml` (db, migrate, api, web on :8080), `.env.docker.example`.
- Daily job for reminders and expired idempotency-key purge: in-process scheduler (`SCHEDULER_ENABLED`, `SCHEDULER_RUN_AT`, `SCHEDULER_ACTOR_EMAIL`) under a Postgres advisory lock, catch-up after downtime, CLI `python -m app.jobs.daily` (`AC-24.14`–`24.17`).
- `GET /health/ready` (database ping, 503 when down) (`AC-24.6`, `24.7`).
- `X-Request-ID` on every response and in every log line; `LOG_FORMAT=json` (`AC-24.4`, `24.5`).
- `429 RATE_LIMITED` with `Retry-After`: sign-in 5/min per email and per client IP; `/assistant/turn` + `/rag/query` 10/min and 200 per business day per user (`AC-24.8`–`24.13`).
- Security headers on API responses; HSTS with `APP_ENV=production` (`AC-24.18`, `24.19`).
- `.gitleaks.toml` (default rules + Groq, which the defaults miss), `.gitleaksignore`, `.pre-commit-config.yaml`.
- `backend/requirements-dev.txt`; `docs/11-Environment-and-Runbook.md`; ADR-0020; US-24 (AC-24.1–24.20); Postman "Health (CC-14)" request.

### Changed
- CORS origins come from `CORS_ORIGINS`; the app refuses to start with a short or placeholder `JWT_SECRET_KEY`, placeholder passwords, or `*` origins in production (`AC-24.1`–`24.3`).
- `requirements.txt` holds runtime packages only; test and lint tools moved to `requirements-dev.txt`.
- `npm start` / `npm run backend` work on macOS and Linux (`{venv}` resolves to `.venv/bin` or `.venv\Scripts`).
- RAG keyword scoring passes tokens through `escape_like` (`AC-24.20`).

### Removed
- `backend/uv.lock` (unused); `frontend/tsconfig.tsbuildinfo` is no longer tracked.

### Security
- Unhandled errors are logged with a stack trace and request ID (previously swallowed). Failed sign-ins go to the `app.security` log without the password; unknown emails cost one bcrypt check, so timing no longer reveals accounts.

## [Unreleased] – CC-13 Assistant demo fixes – 2026-12-05

Spec: [docs/specs/CC-13-assistant-demo-fixes.md](docs/specs/CC-13-assistant-demo-fixes.md).

### Fixed
- Assistant contract card showed `Owner: –` and `Expiry: –` for every contract; it now shows supplier, status, notice deadline and days to notice, the fields `get_contract` returns (`AC-22.16`).
- With Groq on, "What is the notice period for NS-2026-0001?" returned only a contract card; clause questions now go to document search, as the rules router already did (`AC-22.17`).
- A contract-scoped assistant panel suggested questions about NS-2026-0001; suggestions now name the scoped contract (`AC-22.18`, `AC-22.19`).
- Flaky `WorkspacePage` tests in a full `npm test` run: Testing Library async queries wait up to 5 s (`setup.ts`); no assertion changed.


### Added
- Contract header **Start renewal** button for At risk / Due soon contracts (Owner, Procurement, Admin; disabled when the supplier is blocked); opens the existing renewal review cycle dialog (`AC-17.9`, 3 tests).

### Changed
- Seed: approved cycles for NS-2026-0005 (Legal) and NS-2026-0008 (Legal, Finance, Security) now carry every mandatory approval; `_ensure_approved_cycles_complete` backfills an existing database. Visibility counts in `test_auth_and_visibility.py` updated accordingly.
- Login form: removed placeholder values that looked like pre-filled credentials.
- Overview KPI titles shortened to "Active" and "In review".
- Contract page: the inline compact Ask panel is removed; the "Ask about this contract" button (scoped assistant) stays.
- `10-Real-Simulated-Backlog.md`: dated 5 Dec 2026, test counts refreshed, RAG / MCP / chatbot and other shipped items moved from Backlog to Real.

### Security
- `GROQ_API_KEY` no longer has a hard-coded default in `app/knowledge/config.py`; it is read from `backend/.env` only. Pytest pins `ANSWER_PROVIDER=extractive` so the suite never calls Groq.

## [Unreleased] – CC-12 Portfolio overview dashboard (Phase 1) – 2026-12-05

Spec: [docs/specs/CC-12-portfolio-dashboard.md](docs/specs/CC-12-portfolio-dashboard.md) · Decision: [ADR-0019](docs/adr/0019-portfolio-overview-dashboard.md).

### Added
- `GET /api/v1/dashboard/summary` (`backend/app/dashboard/`): live value per currency, active contracts, notice ≤ 90 days, at risk, awaiting me, open review cycles, and top-8 Needs action with `needs_action_total` – every figure through `visibility_predicate`; At risk / Awaiting me reuse `get_workspace_summary`. Read-only, no audit event, no migration, no new dependency.
- Frontend **Overview** page (`/overview`, first sidebar item, Lucide `Gauge`): `KpiCard`, `NeedsActionTable`, loading / error-with-Retry / empty states; cards open the Workspace with the matching bucket or filter, rows open `/contracts/:id`. Notice ≤ 90 days card is display-only (PO amendment).
- Docs & tests: `ADR-0019`, `US-23` (`AC-23.1..23.16`), regenerated `docs/openapi.yaml`, `design-system/northstar/pages/overview.md`, Postman requests (200 + 401), `test_dashboard_summary.py` (21 tests, leakage first) and `Dashboard.test.tsx` (10 tests).

### Changed
- A contract with a value but no currency counts as "without value" on the overview (PO, 5 Dec 2026).
- `10-Real-Simulated-Backlog.md`: current-state dashboard is Real; cycle-time/trend reporting stays in the backlog.

## [Unreleased] – CC-11 Northstar Assistant (Chatbot) – 2026-12-05

Spec: [docs/specs/CC-11-assistant-chatbot.md](docs/specs/CC-11-assistant-chatbot.md) · Decision: [ADR-0018](docs/adr/0018-in-app-assistant-read-only-tools-and-routing.md).

### Added
- Migration `0018_assistant_turn_audit`: added `ASSISTANT_TURN` to `northstar.audit_action`.
- `backend/app/assistant/`: 6 read-only in-process tools (`search_documents`, `list_due_renewals`, `list_my_pending_reviews`, `get_contract`, `get_supplier`, `list_expiring_compliance`) + `refuse`, deterministic `RulesRouter`, `GroqRouter` (`openai/gpt-oss-120b` function-calling with follow-up rewrite and fallback to rules), and `POST /api/v1/assistant/turn` with scope checks and `ASSISTANT_TURN` audit (no question/answer text).
- Frontend: `AssistantLauncher` (floating button + `Ctrl + /`), `AssistantPanel` (420 px side panel, scope chip, Escape/focus restore), `AssistantConversation` (bubbles, `"Searched for: …"`, RAG citations, data tables, entity cards, candidate chooser, refusal deep links), and shared `/ask` full-screen view.
- Docs & tests: `ADR-0018`, `US-22` (`AC-22.1..22.15`), regenerated `docs/openapi.yaml`, `design-system/northstar/pages/assistant.md`, 5 backend test files (15 tests), and `Assistant.test.tsx` (3 tests).

## [Unreleased] – CC-10 Contract Knowledge Assistant (RAG) & MCP Tools – 2026-12-05

Spec: [docs/specs/CC-10-rag-and-mcp.md](docs/specs/CC-10-rag-and-mcp.md) · Decisions: [ADR-0015](docs/adr/0015-rag-retrieval-versions-and-citations.md), [ADR-0016](docs/adr/0016-document-chunks-row-level-security.md), [ADR-0017](docs/adr/0017-mcp-server-auth-and-confirm-gate.md).

### Added
- Migrations `0016_document_chunks_and_rag` (conditional `pgvector` extension, `document_chunks` with HNSW cosine + `pg_trgm` GIN indexes, `ingest_status`/`ingest_error`, `RAG_QUERY` & `MCP_ACTION_CONFIRMED` audit actions) and `0017_document_chunks_rls` (`FORCE ROW LEVEL SECURITY` + `can_read_document_chunk`).
- `backend/app/knowledge/`: `structure_recursive` and `fixed` chunkers, `FastEmbedEmbedder` (`BAAI/bge-small-en-v1.5`, 384 dims) & `FakeEmbedder`, idempotent `ingest_version` hooked after extraction, `scripts/ingest_all.py`, hybrid RRF + keyword retrieval (`POST /api/v1/rag/query`) with K5 version selection and SQL visibility predicates, and optional `GroqAnswerGenerator` with confidential-source and citation guards.
- `backend/mcp_server/`: stdio MCP server (`MCPServer`) authenticating via `POST /auth/login` with `X-Northstar-Client: mcp` audit attribution, 5 read-only tools (`get_contract`, `list_due_renewals`, `list_my_pending_reviews`, `get_supplier`, `search_contract_documents`), and confirm-gated `start_renewal`, plus `docs/mcp/` setup guide.
- Frontend: `AskNorthstarPage` (`/ask`), contract-scoped `AskPanel` on contract detail, numbered citation chips opening `DocumentViewer` at `#page=n`, and `AskNorthstar.test.tsx`.

## [Unreleased] – CC-07 Contract Page, Findability, and Supplier 360 – 2026-12-01

Spec: [docs/specs/CC-07-contract-page-and-supplier-360.md](docs/specs/CC-07-contract-page-and-supplier-360.md) · Decision: [ADR-0013](docs/adr/0013-supplier-lifecycle-and-blocking-rules.md) · Closes OD-4.

### Added
- Migration `0014_supplier_lifecycle_and_risk`: `ONBOARDING` and `BLOCKED` values on `supplier_status`, `supplier_risk` enum (`LOW`, `MEDIUM`, `HIGH`), `suppliers` risk/status-reason columns, and `SUPPLIER_STATUS_CHANGED`, `SUPPLIER_RISK_UPDATED`, `CONTRACTS_EXPORTED` audit actions; seed updated with `SUP-0005` `BLOCKED`, `SUP-0009` `ONBOARDING`, and S1–S6 risk ratings.
- Supplier lifecycle & Supplier 360 APIs: `POST /suppliers/{id}/status` (with S1 transitions, 10–300 char reason checks, S7 visibility-safe `409 SUPPLIER_HAS_LIVE_CONTRACTS`), `GET /suppliers/{id}/overview` (per-currency totals & KPIs via `visibility_predicate`), `GET /suppliers/{id}/activity`, plus `risk` filter and `visible_contract_count` on `GET /suppliers`.
- Blocking guards (S6): non-`ACTIVE` suppliers blocked on `POST /contracts`; `BLOCKED` suppliers blocked (`422 SUPPLIER_BLOCKED`) on `AMENDMENT`/`RENEWAL` cycles and `RENEW` decisions (`RENEGOTIATE`/`TERMINATE` remain allowed).
- Contract findability, export, and amendments: repeatable `status`/`category`, `supplier_id`, `owner_id`, `mine`, `value_min`/`value_max`, `sort`/`order` on `GET /contracts`; `q` matches `Supplier.supplier_code` and `Supplier.erp_reference` (OD-4); `GET /contracts/export.csv` (UTF-8 BOM, audited); `GET /contracts/{id}/amendments` read-only register.
- Frontend pages & components: `ContractPage` (`/contracts/:id`) with lifecycle stepper, blocked-supplier banner, and keyboard-navigable hash-synced tabs; `SupplierPage` (`/suppliers/:id`) with KPIs, contracts table, activity, and lifecycle/risk modals; `ContractListFilters` with URL-synced filters, sort, Owned by me, and Export CSV; deep links from notification bell, email log, and workspace.
- Docs & tests: `ADR-0013`, regenerated `docs/openapi.yaml`, `US-17`/`US-18` (`AC-17.1..17.8`, `AC-18.1..18.7`), design-system pages (`contract-page.md`, `supplier-360.md`), 4 new backend test files, and 3 new frontend Vitest suites (109 tests passing).

## [Unreleased] – CC-06 Unified ReviewCycle Workflow – 2026-11-29

Spec: [docs/specs/CC-06-unified-review-cycle.md](docs/specs/CC-06-unified-review-cycle.md) · Decision: [ADR-0012](docs/adr/0012-unified-review-cycle.md) (supersedes [ADR-0011](docs/adr/0011-renewal-workflow-model.md)).

### Added
- Migration `0013_unified_review_cycles`: tables `review_cycles` (one active cycle per contract), `review_steps`, `review_round_events`, plus `contracts.uplift` and `contracts.auto_renewal`; idempotent backfill of `contract_approvals`, `renewal_cases`, `renewal_reviews`, and C1–C8 seed cycles.
- `backend/app/reviews/` (`config`, `models`, `schemas`, `repository`, `dependencies`, `service`, `router`): 12 unified `/review-cycles` & `/contracts/{id}/review-cycles/current` endpoints across `INITIAL_APPROVAL`, `AMENDMENT`, and `RENEWAL`.
- Sequential step progression (`sequence = 1, 2, ...`): only active `IN_REVIEW` step in an `IN_REVIEW` cycle triggers `Awaiting me`.
- Required-role evaluator & entry gate: `LEGAL` always, `FINANCE` when effective value `> FINANCE_REVIEW_THRESHOLD` (`100000`, env-configurable), `SECURITY` for `IT_SERVICES` / `SOFTWARE` / `CLOUD_HOSTING`; default due date `notice_deadline - 14d`.
- Reviewer screen payload (`GET /review-cycles/{id}/review-view`): `"what changed"` diff against baseline approved version, key-terms card (`uplift`, `auto_renewal`), role-specific checklists, `APPROVE` / `RETURN` (+ `decision_category` + `decision_reason`) / terminal `REJECT`, and current-round-only `"Recorded:"` state.
- Selective return-resubmit loop (`POST /review-cycles/{id}/resubmit`) requiring a new document version and/or written `owner_response` per returned step.
- Audited step delegation (`POST /review-cycles/{id}/steps/{step_id}/delegate`, `REVIEW_STEP_DELEGATED`) and strict Admin block on decisions (`403 ADMIN_CANNOT_APPROVE`, audited `PERMISSION_DENIED`).
- Completion paths: `INITIAL_APPROVAL` signed copy upload (`is_signed=true`) transitions contract straight to `ACTIVE` (`effective_date = today` if unset); `AMENDMENT` applies proposed terms to `ACTIVE` contract; `RENEWAL` records outcome (`RENEW`/`RENEGOTIATE`/`TERMINATE`) and notice proof.
- Deadlines: `REVIEW_DUE_SOON` 2-day pre-due reminder and `REVIEW_ESCALATED` to contract owner + visible `PROCUREMENT` when overdue or `notice_deadline <= 14d` away.
- Unified frontend components (`ReviewCyclePanel`, updated `ReviewPanelModal`, `OpenCycleModal`, `AssignStepsModal`, `ResubmitCycleModal`, `DelegateStepModal`, `RenewalOutcomeModal`, `RecordNoticeModal`), `reviews.ts` API client, `US-16` / `AC-16.1–16.44`, 82 backend pytest + 104 frontend Vitest tests, Postman folders 5 & 8, flow F14, screens S15–S16, and regenerated `docs/openapi.yaml`.

### Changed
- Signed copy upload on an `APPROVED` initial contract transitions straight to `ACTIVE` (sets `effective_date = today` when unset).
- `POST /contracts` enforces initial status `DRAFT`.

### Removed
- Tables `contract_approvals`, `renewal_cases`, `renewal_reviews` (backfilled in `0013`).
- Retired endpoints `/contracts/{id}/approvers*`, `/contracts/{id}/submit`, and `/renewals/*`, and removed `backend/app/renewals/`, `approver_service.py`, `approvers_router.py`, `frontend/src/api/renewals.ts`, `ApprovalsPanel.tsx`, `ManageApproversModal.tsx`, `RenewalSection.tsx`, `RenewalDialogs.tsx`.

## [Unreleased] – Renewal amendments, controls, and submit workflow – 2026-11-29

### Added
- Migration `0011_renewal_amendment_terms`: `renewal_cases` columns (`resubmit_note`, `proposed_value`, `proposed_currency`, `proposed_expiry_date`, `proposed_notice_period_days`, `returned_at_version_no`) and `ResubmitRenewalRequest` schema.
- Migration `0012_renewal_controls_and_ref_counter`: `renewal_reviews.due_date`, `renewal_cases.resubmit_count` / `last_return_reasons`, `contract_ref_counters` table for gapless `NS-YYYY-nnnn` references, and `RENEWAL_ESCALATED` audit/notification event type.
- `POST /api/v1/contracts/{contract_id}/submit` endpoint (`DRAFT` → `IN_REVIEW`).
- ISO-4217 currency validation/catalog (`backend/app/core/currencies.py`, `frontend/src/utils/currencies.ts`).

## [Unreleased] – CC-04 renewal workflow and review UI – 2026-11-29

Spec: [docs/archive/specs/CC-04-renewal-workflow-and-review-ui.md](docs/archive/specs/CC-04-renewal-workflow-and-review-ui.md) · Decision:
[ADR-0011](docs/adr/0011-renewal-workflow-model.md) · Closes OD-3 (mandatory return reason).

### Added
- Migration `0010_renewal_cases_and_reviews`: tables `renewal_cases` (partial unique index on `OPEN`/`IN_REVIEW`) and
  `renewal_reviews`, renewal audit actions (`RENEWAL_*`), renewal notification event types, and idempotent pilot
  contract **C8** (`NS-2026-0008`, Apex IT Services – Managed Support 2025, `ACTIVE`, expiry `2027-01-31`, notice 60d).
- `backend/app/renewals/` (`models`, `schemas`, `repository`, `service`, `router`, `dependencies`):
  - `POST /contracts/{id}/renewals`, `GET /contracts/{id}/renewals`, `GET /renewals/{id}`, `GET /renewals/due?days=90`
  - `PUT /renewals/{id}/reviewers`, `POST /renewals/{id}/reviews/decision` (`409 DOCUMENT_CHANGED`, `422 RETURN_REASON_REQUIRED`),
    `POST /renewals/{id}/resubmit` (B2)
  - `POST /renewals/{id}/recommendation`, `POST /renewals/{id}/decision` (`RENEW`/`RENEGOTIATE`/`TERMINATE`, R1/B3/R4)
  - `POST /renewals/{id}/notice` (`notice_on_time`, `TERMINATE` → `TERMINATED`, `409 NOTICE_ALREADY_RECORDED`)
- Enforced `422 RETURN_REASON_REQUIRED` (R2) on `POST /contracts/{id}/approvers/decision` and included pending renewal
  reviews in `AWAITING_ME` and `visibility_predicate`.
- Frontend Review contract panel (`ReviewPanelModal.tsx`) for both contract approvals and renewal reviews, `RenewalSection.tsx`
  and `RenewalDialogs.tsx` (`design-system/northstar/pages/renewal.md`), `"Renewal open"` list badge, and `If-Match` fix
  on `submitApprovalDecision`.
- US-13 with AC-13.1–13.15; 11 pytest tests (`test_renewals.py`) and 4 Vitest tests (`RenewalAndReview.test.tsx`);
  Postman folder `"8. Renewals (CC-04)"`; flow F13; updated `docs/03`–`10` and regenerated `docs/openapi.yaml`.

## [Unreleased] – CC-03 in-app notifications and simulated email log – 2026-11-29

Spec: [docs/specs/CC-03-notifications.md](docs/specs/CC-03-notifications.md) · Decision:
[ADR-0010](docs/adr/0010-notifications-in-app-and-simulated-email.md) · Closes OD-6.

### Added
- Migration `0009_notifications_and_email_log`: tables `notifications` and append-only `email_log`
  (unique `(recipient, dedupe_key)`), audit actions `REMINDERS_RUN` and `NOTIFICATION_READ`.
- `backend/app/notifications/` (router, service, repository, models, schemas). Notifications plus a `SIMULATED`
  email row when a `PENDING` approver is assigned or a contract is `RETURNED`.
- `POST /notifications/run-reminders` (Procurement/Admin): 90/60/30-day notice reminders once per threshold to the
  owner and next-action owner; Monday escalation of At-risk / overdue-review contracts to Procurement & Admin once
  per ISO week. Idempotent through `dedupe_key`.
- `GET /notifications`, `POST /notifications/{id}/read` (`If-Match`, `409 STALE_NOTIFICATION_VERSION`),
  `POST /notifications/read-all`, `GET /email-log` (Admin all visible, others own); `404 NOTIFICATION_NOT_FOUND`.
- Header notification bell with unread badge, list, one-click contract link, Mark as read / Mark all as read.
- Simulated Email Log page (`/email-log`, all roles) with Run reminders for Procurement/Admin.
- US-12 with AC-12.1–12.9; 14 pytest and 12 Vitest tests; Postman folder "7. Notifications (CC-03)";
  flow F12; screens S13/S14; `design-system/northstar/pages/email-log.md`.

### Security
- All notification and email-log reads apply `visibility_predicate` (incl. confidential); escalation recipients
  are filtered by it, so Procurement is never notified about confidential contracts it cannot see. Reading
  another user's notification is audited as `PERMISSION_DENIED`.

## [CC-02] – documentation maintenance – 2026-11-29

Spec: [docs/specs/CC-02-documentation-maintenance.md](docs/specs/CC-02-documentation-maintenance.md).

### Added
- `CLAUDE.md` with workflow, backend/frontend rules and the docs definition of done.
- Claude Code skills committed in `.claude/skills/` (13 skills) with `skills-lock.json`; added
  `documentation-and-adrs`, `code-review-and-quality`, `git-workflow-and-versioning`.
- `docs/README.md` (docs index), `docs/specs/README.md` (spec template and lifecycle), this changelog.
- `docs/00-Discovery-and-Problem.md`, ADRs in `docs/adr/`, `docs/09-Test-Evidence.md`,
  `docs/10-Real-Simulated-Backlog.md`, design-system page rules for contract creation, suppliers, users and dialogs.
- `backend/scripts/export_openapi.py`; `docs/openapi.yaml` is now generated from the code.

### Changed
- PRD, user stories, API spec, data model (Mermaid ER), flows (F7–F11), screen designs and solution design
  brought in line with the code.
- Postman: older PATCH/PUT requests send `If-Match`.

### Moved
- Design system to `design-system/northstar/`; discovery answers to `docs/discovery/`; brief PDFs to
  `docs/reference/`; pre-build mockups to `docs/archive/mockups-2026-11-28/`.

### Removed
- `docs/03-Acceptance-Criteria.v1.1.bak.md` and `pdf/Northstar-MVP1-Solution-Design.pdf` (stale; kept in git history).

## [CC-01 backlog] – resume, duplicate warning, simulated ERP – 2026-11-29

Commit `85d8a59`. ACs AC-7.22–7.31, AC-8.50–8.64.

### Added
- **Resume unfinished contract**: `setup_incomplete` on list and detail, "Setup incomplete" badge,
  **Continue setup** reopens the wizard at the missing step; **Back** buttons (step 3→2, 2→1) re-save with PATCH.
- **Duplicate warning (warn, not block)**: `GET /api/v1/contracts/duplicate-check`, wizard banner with
  "This is not a duplicate", `duplicate_acknowledged` in the `CONTRACT_CREATED` audit ([ADR-0005](docs/adr/0005-duplicate-warning-not-block.md)).
- **Simulated ERP supplier lookup**: mock adapter over `backend/data/erp_suppliers.json`, `GET /api/v1/erp/suppliers`
  and `/erp/suppliers/{ref}`, `ERP_MOCK_FAIL` outage switch, "Unverified" badge, ERP lookup panel with Retry
  ([ADR-0006](docs/adr/0006-erp-optional-simulated-master.md)).

## [CC-01] – contract maintenance – 2026-11-29

Commit `4150743`. ACs AC-8.35–8.49, AC-9.17–9.20, AC-10.27–10.31.

### Added
- **Edit contract** dialog and edit rules: after approval only working details change, otherwise
  `422 AMENDMENT_REQUIRED`; date/commercial edits before approval reset completed reviews
  ([ADR-0002](docs/adr/0002-edit-rules-after-approval.md), [ADR-0003](docs/adr/0003-effective-date-editable-after-approval.md)).
- **Upload new version** dialog with review-reset warning.
- **Manage approvers** dialog; decided approvers locked.
- Shared `ModalShell` dialog component; shared review-reset function `backend/app/contracts/reviews.py`.

### Fixed
- Changing the owner to an assigned approver now returns `422 SELF_APPROVAL_NOT_ALLOWED`.

### Security
- Only Admin may remove the confidential flag (`403 CONFIDENTIAL_UNSET_ADMIN_ONLY`, audited as
  `PERMISSION_DENIED`) ([ADR-0004](docs/adr/0004-confidential-unset-admin-only.md)).

## [D5] – confidential contracts – 2026-11-29

Commit `8bd9fd1`, migration `0008_contract_confidential_and_created_by`.

### Added
- `contracts.confidential` and `contracts.created_by_user_id`; seed contract C7 (Lexis Partners, confidential).
- `VISIBILITY_MODE=SCOPED` as the configured default (`backend/.env.example`).

### Security
- Confidential contracts hidden from unassigned users, including Procurement, in both visibility modes; Admin sees all;
  denied access returns 404 and is audited ([ADR-0001](docs/adr/0001-visibility-scoped-and-confidential.md)).

## [Item 7] – contract category and legacy SharePoint link – 2026-11-29

Commit `f1c42ae`, migration `0007_contract_category_and_source_reference`.

### Added
- Contract `category` (fixed list, pre-filled from the supplier) and `source_reference` (https link to the legacy
  SharePoint location, reference only) ([ADR-0009](docs/adr/0009-legacy-sharepoint-link-reference-only.md)).

## [D-series review fixes] – workflow guards, concurrency, audit – 2026-11-28

Commits `835a786`…`04f0158` (28 Nov, 21:38–22:30), migrations `0004`–`0006`. The repo names D2, D4 and D7
explicitly; the remaining review items are described by what they changed.

### Added
- `PERMISSION_DENIED` audit action for failed 403 / SCOPED-404 attempts (migration `0004`).
- Review decisions (`POST /contracts/{id}/approvers/decision`), signed-copy flag and `effective_date`, status
  transition guards for APPROVED / SIGNED / ACTIVE (D4, migration `0005`).
- Approver diff update that keeps existing rows; decided approvers cannot be removed (D2, `409 DECIDED_APPROVER_LOCKED`).
- Optimistic locking (`version` columns, `If-Match` required → `428` / `409`) and `Idempotency-Key` on creates with
  the `idempotency_keys` table (D7, migration `0006`) ([ADR-0008](docs/adr/0008-optimistic-locking-and-idempotency.md)).

## [MVP1 base] – Contract Workspace – 2026-11-28

Commits `c9ce178`…`f2300ca` and the user-management commits `b4f6765`…`03de2f6`; migrations `0001`–`0003`.

### Added
- PostgreSQL schema `northstar`, Alembic migrations, idempotent seed (8 users, 7 suppliers, contracts C1–C6).
- JWT sign-in (15 minutes), role-based write permissions, append-only audit.
- Workspace: Due soon / Awaiting me / At risk tiles, list, search, detail, View source with version history
  (documents stored in PostgreSQL).
- Supplier management (UI + API) with ISO 3166 country validation.
- 3-step Contract Creation wizard (details, document, approvers).
- Admin user management (UI + API).
- Vitest UI suite, pytest suite, Postman collection and README demo walkthrough.

## [CC-08] - 2026-12-01
- Added generic document management (`documents`, `document_versions`, `document_files`, `document_texts`) for contract attachments, supplier compliance documents, and the controlled Library (`0015_documents_and_text_extraction.py`, ADR-0014).
- Added PDF (`pypdf`) and DOCX (`python-docx`) text extraction on upload and `scripts/extract_all.py` backfill.
- Added `/api/v1/documents` CRUD, versioning (`If-Match` / `Idempotency-Key`), duplicate SHA-256 warning, archive with reason, visibility-safe `/api/v1/documents/search`, and 60/30/0-day compliance expiry reminders + `compliance_expired` flag.
- Added `/documents` page (All documents + Library + Inside documents search), Contract page Documents tab (Agreement + Attachments), Supplier 360 Documents tab, and `DocumentDetailDrawer` / `UploadDocumentModal` / `ArchiveDocumentModal`.
