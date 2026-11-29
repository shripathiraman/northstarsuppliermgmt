# CC-02 – Documentation maintenance and Claude Code setup

> **How to run this in Claude Code (repo root `D:\nothstarsuppliermgmt`):**
>
> ```
> Read docs/specs/CC-02-documentation-maintenance.md and follow it.
> Use the skills spec-driven-development → planning-and-task-breakdown → incremental-implementation,
> then documentation-and-adrs for T4, and code-review-and-quality before the final commit.
> ```
>
> If the agent-skills slash commands are installed as a plugin you can instead run
> `/spec docs/specs/CC-02-documentation-maintenance.md`, `/plan`, `/build`, `/test`, `/review`.
> Do **not** run `/ship`.
>
> **Status:** approved by the product owner on 29 Nov 2026 · **Built 29 Nov 2026** (see §8) – awaiting product-owner verification.

---

## 1. Why

The code has moved faster than the documents. Several docs still describe a read-only MVP1 with no
editing, no ERP and no confidential contracts, the same acceptance criteria exist in two files, the
design system sits where the ui-ux-pro-max skill cannot find its page rules, and there is no
`CLAUDE.md`, so the three skill sets are applied only when someone remembers to ask.

Outcome of this spec:

1. **One source per fact** – ACs only in `03`, API contract generated from the code, data model and flows
   matching the code.
2. **Everything the brief asks to submit** (Testleaf learner brief §5) exists and is current:
   discovery + open decisions, MVP boundaries, architecture, schema, API, test evidence, real vs simulated
   vs backlog, README demo.
3. **A `CLAUDE.md`** that makes every future change update the right docs and use the right skills.

## 2. Installed skills (from `skills-lock.json`) and what is missing

| Skill | Source | Installed | Used for |
|---|---|---|---|
| spec-driven-development | addyosmani/agent-skills | ✅ | Every change starts as `docs/specs/CC-0x-*.md` |
| planning-and-task-breakdown | addyosmani/agent-skills | ✅ | Splitting a spec into small tasks |
| incremental-implementation | addyosmani/agent-skills | ✅ | One task at a time, one commit per task |
| test-driven-development | addyosmani/agent-skills | ✅ | Test first, test name carries the AC ID |
| api-and-interface-design | addyosmani/agent-skills | ✅ | Endpoints, error codes, schemas |
| security-and-hardening | addyosmani/agent-skills | ✅ | Access control, visibility, confidential |
| frontend-ui-engineering | addyosmani/agent-skills | ✅ | React components, state, API client |
| accessibility-engineering | addyosmani/agent-skills | ✅ | Dialogs, focus, labels, contrast |
| fastapi-best-practices | ofershap/fastapi-best-practices (based on zhanymkanov/fastapi-best-practices) | ✅ | Every backend change |
| ui-ux-pro-max | nextlevelbuilder/ui-ux-pro-max-skill | ✅ | Every UI change, design system |
| **documentation-and-adrs** | addyosmani/agent-skills | ❌ **install in T1** | ADRs, docs index, doc updates |
| **code-review-and-quality** | addyosmani/agent-skills | ❌ **install in T1** | Review before each commit |
| **git-workflow-and-versioning** | addyosmani/agent-skills | ❌ **install in T1** | Commit per task, CHANGELOG |

Install the three missing skills with the **same skills CLI that created `skills-lock.json`**, so they land
in `.claude/skills/` and are recorded in the lock file. If unsure of the command, stop and ask.

## 3. Scope

| ID | Item | Action |
|---|---|---|
| C1 | `CLAUDE.md` (root) | Create – content in §6, verbatim, then adjust paths only if a file moved |
| C2 | `docs/README.md` | Create – docs index + "which doc to update when" |
| C3 | `docs/00-Discovery-and-Problem.md` | Create |
| C4 | `docs/adr/0001…0008-*.md` | Create |
| C5 | `docs/09-Test-Evidence.md` | Create |
| C6 | `docs/10-Real-Simulated-Backlog.md` | Create |
| C7 | `design-system/northstar/pages/{contract-creation,suppliers,users,dialogs}.md` | Create with ui-ux-pro-max |
| C8 | `docs/specs/README.md` | Create – spec template and lifecycle |
| C9 | `CHANGELOG.md` | Create (Keep a Changelog format) |
| M1 | `README.md` | Modify |
| M2 | `docs/01-PRD.md` | Modify |
| M3 | `docs/02-User-Stories.md` | Modify |
| M4 | `docs/03-Acceptance-Criteria.md` | Modify |
| M5 | `docs/04-API-Spec.md` + `docs/openapi.yaml` | Modify – openapi generated from code |
| M6 | `docs/05-Data-Model.md` + ER diagram | Modify |
| M7 | `docs/06-Flows.md` | Modify |
| M8 | `docs/07-Screen-Designs.md` | Modify |
| M9 | `docs/08-Solution-Design.md` + SD diagrams | Modify |
| M10 | `docs/specs/CC-01-contract-maintenance.md` | Modify – final status |
| M11 | `postman/Northstar-MVP1.postman_collection.json` | Modify – If-Match on older PATCH/PUT |
| M12 | `.gitignore` | Modify |
| R1 | `docs/03-Acceptance-Criteria.v1.1.bak.md` | Remove (git history keeps it) |
| R2 | `pdf/Northstar-MVP1-Solution-Design.pdf` | Remove (stale export of `08`) |
| R3 | `docs/specs/design-system/northstar/` | Move to `design-system/northstar/` (root) |
| R4 | `docs/design/screens.html`, `docs/img/S1–S5.png` | Move to `docs/archive/mockups-2026-11-28/` |
| R5 | `Northstar_Supplier_Management_Discovery_Answers_All_81.txt` | Move to `docs/discovery/discovery-answers-81.txt` |
| R6 | `pdf/Testleaf_*.pdf` | Move to `docs/reference/`, delete empty `pdf/` |

**Out of scope:** any behaviour change in `backend/app` or `frontend/src` (except the openapi export script
in T6), RAG, MCP, renewal workflow.

## 4. Rules for this spec

- Use `git mv` for every move so history is kept. Use `git rm` for removals.
- After every move, search the whole repo for the old path (`README.md`, `docs/**`, `CLAUDE.md`,
  `.claude/**`, code comments) and fix every link.
- Facts come from the code and the seed data, not from older docs. When a doc and the code disagree,
  the code wins; if the code looks wrong, stop and ask.
- Every business decision quoted must cite its source: a discovery answer (`Qnn`), the brief, or a decision
  recorded in an ADR. Do not invent decisions.
- One commit per task (T1…T9), message `docs(CC-02 Tn): …`.

## 5. Tasks

### T1 – Repo hygiene and tooling (M12, R1–R6, missing skills)

1. `.gitignore`: replace the lines `.claude/` and `skills-lock.json` with
   ```
   .claude/settings.local.json
   ```
   so `.claude/skills/`, `CLAUDE.md` and `skills-lock.json` are committed and every teammate gets the same
   skills. Keep `.agents/` ignored.
2. Install `documentation-and-adrs`, `code-review-and-quality`, `git-workflow-and-versioning` (see §2).
3. `git mv docs/specs/design-system design-system` (root). ui-ux-pro-max looks for
   `design-system/<project>/MASTER.md` and `design-system/<project>/pages/<page>.md`.
4. `git mv Northstar_Supplier_Management_Discovery_Answers_All_81.txt docs/discovery/discovery-answers-81.txt`.
5. `git mv pdf/Testleaf_FDE_Supplier_CLM_Learner_Discovery_Brief.pdf docs/reference/` and the Week 8 PDF;
   `git rm pdf/Northstar-MVP1-Solution-Design.pdf`; remove the empty `pdf/` folder.
6. `git rm docs/03-Acceptance-Criteria.v1.1.bak.md`.
7. `git mv docs/design/screens.html docs/img/S1.png … docs/img/S5.png docs/archive/mockups-2026-11-28/`
   and add a 3-line `README.md` there: "Pre-build mockups approved on 28 Nov 2026; kept as design history;
   current screens are in docs/07-Screen-Designs.md".
8. Fix every link to the moved files.

### T2 – `CLAUDE.md` (C1)

Create `CLAUDE.md` at the repo root with the content in §6, verbatim. Keep it under 200 lines.

### T3 – Navigation docs (C2, C8, C9)

1. `docs/README.md`: table of every document (path, purpose, owner = "Procurement product owner" or
   "Engineering", source of truth for, update when). Include the "change → docs to update" matrix from
   `CLAUDE.md` §Definition of done.
2. `docs/specs/README.md`: naming `CC-<nn>-<slug>.md`; lifecycle `Draft → Approved → Built → Verified`;
   required sections (Why, Scope, Decisions, Tasks, ACs, Tests/DoD, Guardrails, **Delivery status**);
   CC-01 as the example.
3. `CHANGELOG.md` (Keep a Changelog): entries for MVP1 base, D1–D7 fixes, item 7 (category + legacy link),
   D5 (confidential), CC-01, CC-01 backlog, CC-02 – derive dates and scope from `git log`.

### T4 – Discovery and decisions (C3, C4) – use **documentation-and-adrs**

1. `docs/00-Discovery-and-Problem.md`:
   - Problem statement (move the problem section from `01-PRD.md` here and link to it from the PRD).
   - Discovery method and source (`docs/discovery/discovery-answers-81.txt`, brief PDFs).
   - The 81 questions grouped A–N with a **one-line summary** of each answer (not a copy of the file).
   - Evidence vs reported concerns (Q39), baselines and targets (Q42–Q45).
   - Open decisions still to confirm, each with owner: delegation thresholds (Q15), division visibility
     (Q58), RETURNED reason mandatory (Q48), supplier code / ERP ID in contract search (Q75), real ERP
     integration (Q56), notification channel (Q76).
2. `docs/adr/` with `0000-template.md` (Context / Decision / Consequences / Status / Source) and:
   - `0001-visibility-scoped-and-confidential.md` – SCOPED default, confidential hidden from unassigned
     Procurement, Admin sees all (Q58, Q59, Q68).
   - `0002-edit-rules-after-approval.md` – decision A, review reset, `AMENDMENT_REQUIRED` (Q26, Q49).
   - `0003-effective-date-editable-after-approval.md` – deviation from decision A and why.
   - `0004-confidential-unset-admin-only.md` – decision B.
   - `0005-duplicate-warning-not-block.md` – decision C (Q14, Q34).
   - `0006-erp-optional-simulated-master.md` – decision D, mock adapter, ERP wins on name/country (Q55, Q56, Q81).
   - `0007-acceptance-criteria-single-source.md` – ACs only in `03`, test names carry AC IDs.
   - `0008-optimistic-locking-and-idempotency.md` – If-Match required on updates (428), Idempotency-Key on creates (Q62–Q64).
   - `0009-legacy-sharepoint-link-reference-only.md` – `source_reference` label and placement (Q53, Q56).

### T5 – Product docs (M2, M3, M4, M10)

1. `01-PRD.md`: replace "read-only Contract Workspace" with the current MVP1 scope (workspace +
   contract maintenance + confidential + simulated ERP); update Non-goals, In/Out of scope, Open
   questions (point to `00-Discovery-and-Problem.md` and the ADRs); ERP is "simulated adapter", not "not called".
2. `02-User-Stories.md`: delete all 11 "Acceptance Criteria (headline)" blocks and replace each with a link
   to the story's section in `03`; extend US-7 (ERP lookup, Unverified), US-8 (edit, resume, Back,
   duplicate warning, category, legacy link, confidential), US-9 (upload new version), US-10 (manage
   approvers) – stories only, no ACs.
3. `03-Acceptance-Criteria.md` – D5 baseline fixes:
   - seed tables include **C7** (Lexis, confidential, owner Kavya, Nina Legal approver PENDING,
     expiry 30 Nov 2027, notice 90, deadline 1 Sep 2027, 277 days, no bucket);
   - "Expected tiles" tables for SCOPED (default) and ALL recomputed from the seed (Nina awaiting 1;
     Kavya sees C1, C3, C4, C7 under SCOPED; Admin sees 7);
   - AC-1.4 (Nina sees 7, not 6), AC-2.14 (zero-state example becomes Kavya or Tom),
     AC-7.1 (`SUP-0008`), AC-8.1–8.3 (`NS-2026-0008`);
   - run the backend tests and confirm the numbers in the doc match the assertions.
4. `specs/CC-01-contract-maintenance.md`: update §0 "Verification" and "Commits" rows with the real pytest
   result and commit hashes.

### T6 – API, data, flows, architecture (M5, M6, M7, M9)

1. Add `backend/scripts/export_openapi.py` that imports `app.main.app`, calls `app.openapi()` and writes
   `docs/openapi.yaml` (sorted keys off, YAML, UTF-8). Regenerate `docs/openapi.yaml` with it.
   Add a README line and a `CLAUDE.md` rule: "never edit openapi.yaml by hand".
2. `04-API-Spec.md`: narrative only – endpoint table, error-code catalogue (every `AppError` code in
   `backend/app` with status and meaning – derive by searching the code), concurrency headers,
   example payloads. Link to `openapi.yaml` for schemas.
3. `05-Data-Model.md`: replace `img/ER.png` with a **Mermaid `erDiagram`** generated from the SQLAlchemy
   models (all tables incl. `idempotency_keys`; columns `category`, `source_reference`, `confidential`,
   `created_by_user_id`, `version`). Keep the seed tables in sync with T5.3.
4. `06-Flows.md`: keep F1–F6 but update them, and add (Mermaid):
   F7 edit contract with review reset and `AMENDMENT_REQUIRED`; F8 resume unfinished contract and Back;
   F9 duplicate check (visibility-safe); F10 ERP lookup incl. outage; F11 confidential access decision.
5. `08-Solution-Design.md`: update components (`reviews.py`, `suppliers/erp.py`, `erp_router.py`,
   `ModalShell`, the three maintenance dialogs, `ErpLookupPanel`), endpoints, tables, design-system path;
   replace SD PNGs with Mermaid where practical; delete the PNGs that are replaced.

### T7 – Screens and design system (C7, M8) – use **ui-ux-pro-max**

1. Read `design-system/northstar/MASTER.md`. For each new screen run the skill's page mode
   (`search.py … --page <name> --persist`) or write the page file by hand following MASTER.md:
   `contract-creation.md` (wizard, resume, Back, duplicate banner), `suppliers.md` (ERP panel, Unverified),
   `users.md`, `dialogs.md` (ModalShell, Edit, Upload, Manage approvers). Page rules must describe what is
   **built**, not new designs.
2. `07-Screen-Designs.md`: current screens with real screenshots at 1440 px using seed data (sign in as
   Meera): workspace, filter+search, detail with Edit / Upload / Continue setup, View source, Edit dialog
   (approved contract with locked fields), Upload new version with reset warning, Manage approvers with a
   locked row, wizard with duplicate banner, ERP lookup, Suppliers with Unverified, Users. Save to
   `docs/img/screens/`. **If you cannot capture screenshots, list the required shots in the doc as a
   checklist and stop – the human captures them.**

### T8 – Evidence for the assessment (C5, C6, M1, M11)

1. `docs/09-Test-Evidence.md`:
   - how to run all tests (backend, frontend, Postman/Newman);
   - **traceability table** AC-ID → test file::test name → layer → status, generated by searching test
     names for `ac_` / `AC-` (older tests without AC IDs listed under "not yet traced");
   - the four pass/fail checks from the Week 8 brief slide 10 (self-approval blocked; restricted access
     blocked incl. RAG and MCP – mark RAG/MCP "not built yet"; earlier versions kept; rejection / missing
     evidence handled) with the tests that prove each;
   - latest run results (counts, date) pasted from the actual runs.
2. `docs/10-Real-Simulated-Backlog.md`: three tables – **Real** (contracts, versions, approvals, decisions,
   visibility, confidential, audit, concurrency…), **Simulated** (ERP supplier master, sign-in instead of
   SSO, e-signature, email reminders – say which are not even simulated yet), **Backlog** (renewal workflow,
   alerts 90/60/30, RAG, MCP, delegation, notifications, value thresholds, obligations, certificate dates,
   supplier portal, version comparison). Each row cites its source (Qnn / brief).
3. `README.md`: add "Claude Code setup" (skills in `.claude/skills/`, how to install missing ones, that
   `CLAUDE.md` is read automatically); link `docs/README.md`, `09`, `10`; update the design-system path;
   keep the demo walkthrough current; test counts taken from the actual runs.
4. Postman: add an `If-Match` header to every older PATCH/PUT request, using a pre-request script that
   reads the current ETag (same pattern as "Active contract value change refused").

### T9 – Verify

1. Markdown link check over `README.md`, `CLAUDE.md`, `docs/**` – no broken relative links.
2. `rg -n "docs/specs/design-system|Northstar_Supplier_Management_Discovery|pdf/|v1.1.bak|read-only Contract Workspace|not called in MVP1"` returns nothing outside `docs/archive/` and `CHANGELOG.md`.
3. Backend: `ruff check`, `pytest -v`. Frontend: `npm run typecheck`, `npm run lint`, `npm test`.
4. Run **code-review-and-quality** over the diff; fix findings.
5. Fill §8 "Delivery status" in this file.

## 6. `CLAUDE.md` content (create verbatim)

```markdown
# CLAUDE.md – Northstar Supplier Contract Management (Testleaf FDE Week 8)

Read this before every task. Business context: docs/00-Discovery-and-Problem.md. Decisions: docs/adr/.

## Stack and layout
- Backend: Python 3.13, FastAPI, SQLAlchemy async, Alembic, PostgreSQL (schema `northstar`) – `backend/app/<domain>/` (auth, contracts, suppliers, users, workspace, core).
- Frontend: React + TypeScript + Vite + Tailwind + TanStack Query – `frontend/src/` (api, components/{common,contracts,layout,suppliers,users}, pages, utils, test).
- Design system: `design-system/northstar/MASTER.md`; page rules in `design-system/northstar/pages/`.
- Specs: `docs/specs/CC-<nn>-<slug>.md`. ACs: `docs/03-Acceptance-Criteria.md` (only place ACs live).

## Commands (Windows, from repo root)
- Backend: `cd backend` → `..\.venv\Scripts\ruff.exe check app tests seed.py` · `..\.venv\Scripts\alembic.exe upgrade head` · `..\.venv\Scripts\python.exe -m pytest -v`
- Frontend: `cd frontend` → `npm run typecheck` · `npm run lint` · `npm test`
- OpenAPI: `cd backend` → `..\.venv\Scripts\python.exe scripts\export_openapi.py` (never edit docs/openapi.yaml by hand)
- Run app: `npm start` (root)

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
| Any merged change | `CHANGELOG.md`; test counts in README; `docs/09-Test-Evidence.md` if ACs changed |

## Ask the human before
- Any business rule not in a discovery answer, ADR or approved spec.
- Adding a dependency, adding or editing a migration, changing an existing API response shape.
- Deleting or weakening a test; changing `visibility_predicate`, audit or concurrency rules.

## Never
- Commit secrets (`backend/.env`); log passwords or tokens.
- Let AI features approve, sign, renew or bypass permissions (brief: "AI never approves, signs or renews").
```

## 7. Definition of done

- [x] T1–T9 done, one commit each. Tests run at baseline, after T6 (the only commit with code), after T8 and in T9 – all green (T1–T5 and T7 change no code or tests).
- [x] No behaviour change in `backend/app` or `frontend/src`: `git diff --stat 85d8a59 -- backend/app frontend/src backend/alembic backend/seed.py backend/tests` is empty; the only backend file added is `backend/scripts/export_openapi.py`.
- [ ] `CLAUDE.md` committed (`7fcac1e`) – **loaded check left to the human**: start a new Claude Code session and confirm it is picked up.
- [x] `.claude/skills/` (13 skills, real copies – not symlinks) and `skills-lock.json` committed (`793b66f`).
- [x] Every item C1–C9, M1–M12, R1–R6 ticked in §8 with its commit hash.
- [x] Link check (38 files, 0 broken links or anchors) and the `rg` check in T9 clean (only expected matches – see T9 notes).

## 8. Delivery status

Built 29 Nov 2026 on branch `feature_shri_imp_be_best_practice` (base `85d8a59`).

| ID | Status | Commit | Notes |
|---|---|---|---|
| T1 | ✅ | `793b66f` | `.gitignore` now ignores only `.claude/settings.local.json`. Skills installed with `npx skills add addyosmani/agent-skills -s … -a claude-code --copy -y`. The 9 existing skills were **symlinks into the ignored `.agents/`** (and `core.symlinks=false`), so they were replaced by copies of the same pinned content; otherwise teammates would get broken links. All moves with `git mv`, removals with `git rm`, links fixed. |
| T2 | ✅ | `7fcac1e` | `CLAUDE.md` verbatim from §6 (61 lines); every identifier it names exists in the code. |
| T3 | ✅ | `67e6e19` | `docs/README.md`, `docs/specs/README.md`, `CHANGELOG.md`. The repo names only D2, D4, D5, D7; the other D-series fixes are described by what they changed, not given invented numbers. Brief checklist mirrors learner brief §5 exactly. |
| T4 | ✅ | `7e3fd69` | `00-Discovery-and-Problem.md` (81 one-line summaries, evidence, baselines, OD-1…OD-9) and ADRs 0000–0009 (§3 says 0001…0008; T4 lists nine). Problem statement moved out of the PRD. |
| T5 | ✅ | `1d81e61` | PRD scope, stories (11 AC blocks → links; US-7…US-10 extended), CC-01 §0. **D5 baseline was already applied in `03`** (C7 row, tile tables, AC-1.4, AC-2.14, AC-7.1, AC-8.1–8.3); verified against `test_auth_and_visibility.py` / `test_workspace_and_search.py` (pytest 64/64) and labelled SCOPED as the default. |
| T6 | ✅ | `85b0248` | `export_openapi.py` (PyYAML already present via `uvicorn[standard]`; falls back to JSON). `04` error catalogue from every `AppError` (AST scan). `05` Mermaid ER generated from metadata. `06` F7–F11. `08` rewritten; SD1–3 and ER PNGs deleted (replaced); F1–F6 PNGs archived (not listed for deletion). |
| T7 | ✅ | `441f8c8` | Page rules written by hand from the built components (the generator makes new designs). **Screenshots not captured** – needs a signed-in browser session and a browser-automation dependency; 13-shot checklist in `07` for a human. F8 corrected: no Back 2→1 on resume. |
| T8 | ✅ | `77d0c75` | `09` (traceability generated from the test reports: 51 of 142 tests carry a v2 AC ID; trailing "(AC-x)" titles and docstrings use v1.1 numbering and are listed as not yet traced), `10`, README, Postman If-Match on 7 requests. **Newman not run** (writes to the dev database). |
| T9 | ✅ | this commit | Link check clean; `rg` matches only this spec, a binary brief PDF and two test regexes (`contract\.pdf/`); ruff clean, pytest 64/64, typecheck/lint clean, Vitest 78/78; `openapi.yaml` equals a fresh export; code-review-and-quality: approve, no required changes. |

**Items**

| Item | Commit | | Item | Commit | | Item | Commit |
|---|---|---|---|---|---|---|---|
| C1 `CLAUDE.md` | `7fcac1e` | | M1 README | `77d0c75` (+ `793b66f`, `85b0248`) | | R1 v1.1 AC backup | `793b66f` |
| C2 `docs/README.md` | `67e6e19` | | M2 PRD | `1d81e61` (+ `7e3fd69`) | | R2 solution-design PDF | `793b66f` |
| C3 `00-Discovery-and-Problem.md` | `7e3fd69` | | M3 user stories | `1d81e61` | | R3 design system move | `793b66f` |
| C4 ADRs 0000–0009 | `7e3fd69` | | M4 acceptance criteria | `1d81e61` (+ `793b66f`) | | R4 mockups archived | `793b66f` |
| C5 `09-Test-Evidence.md` | `77d0c75` | | M5 API spec + openapi | `85b0248` | | R5 discovery answers move | `793b66f` |
| C6 `10-Real-Simulated-Backlog.md` | `77d0c75` | | M6 data model + ER | `85b0248` | | R6 brief PDFs, `pdf/` removed | `793b66f` |
| C7 design-system pages (4) | `441f8c8` | | M7 flows | `85b0248` (+ `441f8c8`) | | | |
| C8 `docs/specs/README.md` | `67e6e19` | | M8 screen designs | `441f8c8` (+ `793b66f`) | | | |
| C9 `CHANGELOG.md` | `67e6e19` | | M9 solution design | `85b0248` (+ `793b66f`) | | | |
| | | | M10 CC-01 status | `1d81e61` (+ `793b66f`) | | | |
| | | | M11 Postman If-Match | `77d0c75` | | | |
| | | | M12 `.gitignore` | `793b66f` | | | |

**Open for the human**

- Capture the 13 screenshots listed in `docs/07-Screen-Designs.md`.
- Start a new Claude Code session and confirm `CLAUDE.md` is loaded.
- Run Newman against a freshly seeded database before the demo.
- Confirm or close open decisions OD-1…OD-9 in `docs/00-Discovery-and-Problem.md`, especially OD-9 (code falls back to `VISIBILITY_MODE=ALL` when the variable is missing).
- Follow-ups noticed (not CC-02 scope): move `QuickSupplierModal` / `UserModal` onto `ModalShell` (no Escape / focus trap today); rename the 91 untraced tests to carry AC IDs; add `scripts` to the ruff command in `CLAUDE.md`.

## 9. Guardrails

- Docs and tooling only; the single code addition is the openapi export script.
- Do not change business decisions while documenting them; disagreements go to "Open decisions" in `00`.
- Do not rewrite acceptance criteria wording beyond the D5 baseline fixes listed in T5.3.
- Do not delete design history; archive it.
- Ask before deleting any file not listed in R1–R6.
