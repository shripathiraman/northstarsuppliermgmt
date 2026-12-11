---
artifact: prd
version: "2.0"
created: 2026-11-28
updated: 2026-12-05 (CC-15: scope matches the system as built up to CC-15)
status: implemented – workspace, contract maintenance, review cycles, renewals, suppliers, documents, RAG/MCP, assistant, dashboard, operational hardening
---

# PRD: Northstar Contract Workspace

> Assumptions are marked **[ASSUMPTION]**. Open questions are tracked in [00-Discovery-and-Problem.md §6](00-Discovery-and-Problem.md#6-open-decisions); decisions are recorded in [adr/](adr/).

## Overview

### Problem Statement

Moved to [00-Discovery-and-Problem.md §1](00-Discovery-and-Problem.md#1-problem-statement). In short: *notice deadlines are missed because nobody can see, in one place, who owns the next action on each contract and which version is approved* (Q03, Q32).

### Solution Summary

Northstar is a **post-signature contract control system** for Procurement: one place to see every contract, who owns
the next action, which version is approved and when notice is due, and a controlled review path for approval,
amendment and renewal. It does not draft, negotiate or sign contracts (see Non-Goals).

Every signed-in user sees only the contracts they are allowed to see (`VISIBILITY_MODE=SCOPED` by default,
confidential contracts restricted – [ADR-0001](adr/0001-visibility-scoped-and-confidential.md)). The product has
grown in change sets; each has a spec in [specs/](specs/README.md):

| Area | What users can do | Since |
|---|---|---|
| Workspace | Status tiles (**Due soon**, **Awaiting me**, **At risk**), list with filters, sort and CSV export, search by reference, title, supplier code or ERP id, contract detail, **View source** with version history | MVP1, CC-07 |
| Portfolio overview | `/overview`: live value per currency, Active, Notice ≤ 90 days, At risk, Awaiting me, In review, top-8 Needs action | CC-12 |
| Contract records | Create in a 3-step wizard with resume and duplicate warning; edit under the after-approval rules; upload immutable versions; confidential flag; contract page `/contracts/:id` | MVP1, CC-01, CC-07 |
| Review cycles | One model for **initial approval, amendment and renewal**: entry gate, required roles, sequential steps, return and resubmit rounds, delegation, no self-approval, signed copy activates the contract, renewal outcome and notice proof | CC-06 |
| Notifications | In-app bell, 90/60/30-day notice reminders, step due reminders and escalations, compliance expiry; email is simulated (`email_log`); a daily job runs them | CC-03, CC-06, CC-14 |
| Suppliers | Register and maintain suppliers with a simulated ERP lookup; lifecycle `ONBOARDING` / `ACTIVE` / `BLOCKED` / `INACTIVE`, risk rating, Supplier 360 page; blocked suppliers get no new contract, amendment or renewal | MVP1, CC-07 |
| Documents | Contract attachments, supplier compliance documents with expiry, a document library; versions, archive, PDF/DOCX text extraction | CC-08 |
| Knowledge | Clause questions answered with numbered citations from documents the user may see (RAG); an MCP server for Claude with read tools and a confirm-gated renewal start; the **Northstar Assistant** chat panel with read-only tools | CC-10, CC-11, CC-13 |
| Administration | Admin-only user management | MVP1 |
| Operations | CI, Docker Compose, rate limits on sign-in and AI endpoints, request IDs and logs, readiness check, security headers | CC-14, CC-15 |

**AI never approves, signs or renews** (the brief). AI features are read-only; the one MCP write (`start_renewal`)
opens a draft renewal cycle only after the person confirms.

### Target Users

| Persona | Role |
|---|---|
| Procurement coordinator | Owns the contract record. Sees all non-confidential contracts (confidential ones only when assigned). Registers and maintains suppliers and contracts through the UI or API. |
| Legal reviewer | Sees contracts they review, own or act on (SCOPED). Checks what is awaiting them. |
| Finance reviewer | Sees contracts they review, own or act on (SCOPED). Checks what is awaiting them. |
| Business owner (contract owner) | Sees contracts they own, review or act on (SCOPED). Watches notice deadlines on their own. |
| Compliance / IT Security reviewer | Sees contracts they review, own or act on (SCOPED). Checks what is awaiting them. |
| Admin | Sees everything, including confidential contracts. Writes suppliers/contracts and manages internal user accounts (`Users` UI and `/admin/users` API). |

## Goals & Success Metrics

### Goals

1. Every user can see, in one place, which of their contracts need attention before the notice deadline.
2. Every user can find any contract and its owner, next action and approved document, in seconds.
3. Every approval, amendment and renewal follows one controlled, audited review path, so no renewal is decided by default.
4. Users can answer clause questions from the approved documents they may see, with citations, without the AI acting on their behalf.

### Success Metrics

| Metric | Current Baseline | Target | Timeline |
|---|---|---|---|
| Time to find owner, next action, notice deadline and approved document for a named contract | TBD – measure in demo (manual: Excel + SharePoint + Outlook) **[ASSUMPTION: several minutes]** | ≤ 30 seconds | Demo, Sunday |
| Registered contracts with a visible notice deadline | 0% (no single view) | 100% | Demo |
| Tile counts matching the business rules in a SQL check of the seed data | n/a | 100% match on every seed scenario | Demo |
| Write attempts by non-Procurement roles that succeed (negative tests) | n/a | 0 | Demo |

### Non-Goals

- **Not a pre-signature CLM:** no request intake for business owners, no authoring from templates or clause library,
  no redlining or negotiation rounds. Buyers who need these use a dedicated CLM; Northstar may integrate later.
- **No e-signature yet:** a signed copy is uploaded with `is_signed=true`. A simulated signing step is planned in its
  own spec (product owner, 5 Dec 2026; [10](10-Real-Simulated-Backlog.md)).
- **Not a document editor:** documents are read-only; changes arrive as new versions.
- **AI does not act:** no AI approval, signature, renewal decision or permission bypass.
- **No live integrations:** ERP supplier master, email delivery and sign-in (SSO) are simulated.
- **No obligation tracking** and no cycle-time or trend reporting yet ([10](10-Real-Simulated-Backlog.md)).

## User Stories

Epic story, from the checklist:

> As a user (Procurement / Legal / Finance), I want to see all my contracts grouped by Due soon, Awaiting me and At risk, with details such as owner, deadlines and next action, so that I can act before notice deadlines are missed.

| ID | User Story | Priority |
|---|---|---|
| US-1 | As an internal user, I want to sign in with my own identity, so that my tiles and Awaiting me reflect my own work, and access can be narrowed later without rework. | P0 |
| US-2 | As a contract stakeholder, I want status tiles with counts for Due soon, Awaiting me and At risk, so that I know at a glance where my attention is needed. | P0 |
| US-3 | As a contract stakeholder, I want a list of my contracts sorted by nearest notice deadline, so that the most urgent ones are always at the top. | P0 |
| US-4 | As a contract stakeholder, I want to search by contract reference, title or supplier, so that I can open a specific contract without browsing. | P0 |
| US-5 | As a contract stakeholder, I want to see a contract's owner, key dates, status, next action, approvals and recent activity on one panel, so that I know what happens next and who is responsible. | P0 |
| US-6 | As a contract stakeholder, I want to open the approved source document, and earlier versions if needed, so that I always read the right version. | P0 |
| US-7 | As a Procurement coordinator, I want to register and maintain suppliers (UI + API), optionally from the ERP supplier master, so that contracts are linked to a validated supplier record. | P0 |
| US-8 | As a Procurement coordinator, I want to register and maintain a contract with its key dates and owner (UI + API), so that it appears in the workspace and stays correct. | P0 |
| US-9 | As a Procurement coordinator, I want to upload document versions to a contract through an API/UI, so that the workspace always shows the approved version and keeps earlier ones. | P0 |
| US-10 | As a Procurement coordinator, I want to assign reviewers to a contract through an API/UI, so that each reviewer sees what is awaiting them (since CC-06: the steps of a review cycle, US-16). | P0 |
| US-11 | As an Admin, I want to search, create, edit, and activate/deactivate internal users through an Admin-only UI and API, so that user access and roles are managed without editing seed scripts. | P1 |

Stories US-12 to US-24 (notifications, review cycles, contract page, Supplier 360, documents, RAG, MCP, assistant, dashboard, operational hardening) are indexed in [02-User-Stories.md](02-User-Stories.md); their acceptance criteria are in [03-Acceptance-Criteria.md](03-Acceptance-Criteria.md).

## Scope

### Prerequisite

Contract data is created through the UI or the APIs (Swagger / Postman). The data covers Procurement, Finance, Legal and Security participation. A seed script loads a known demo data set (see `05-Data-Model.md` §Seed data).

### In Scope

**Contract Workspace (UI + read APIs)**

1. Sign in with a seeded user; the user's role and identity drive what is visible.
2. Status summary tiles with counts: Due soon / Awaiting me / At risk. Clicking a tile filters the list.
3. A list of the contracts visible to the user (BR-7).
4. Search by contract reference, title or supplier name.
5. A detail panel for the selected contract: owner, expiry, notice deadline, status, next action, approvals, activity, current version.
6. **View source**: opens the document of the current version inline (read-only), with version history.

**Supplier Management (UI + API)**

7. Search, filter, create, read, edit, and deactivate/activate suppliers (`Suppliers` sidebar tab & `/api/v1/suppliers`).

**Contract Creation and maintenance (UI + API)**

8. Create contracts (`Contract Creation` 3-step wizard & `/api/v1/contracts`) with Back, resume of unfinished setup, duplicate warning, category, legacy SharePoint link and Confidential flag.
9. Upload document versions (PDF/DOCX stored in PostgreSQL `contract_version_files`), at creation and later (**Upload new version**).
10. Assign reviewers, at creation and later; since CC-06 these are the steps of a review cycle (FR-25).
10a. **Edit** a contract under the after-approval rules ([ADR-0002](adr/0002-edit-rules-after-approval.md), [ADR-0003](adr/0003-effective-date-editable-after-approval.md)); only Admin removes the Confidential flag ([ADR-0004](adr/0004-confidential-unset-admin-only.md)).
10b. Supplier lookup in the **simulated ERP** supplier master, with an outage switch for the failure demo ([ADR-0006](adr/0006-erp-optional-simulated-master.md)).

**User Management (`ADMIN`-only UI + API)**

11. Search, filter (role/status), create, edit, reset passwords, and activate/deactivate internal users (`Users` sidebar tab & `/api/v1/admin/users`).

**Cross-cutting**

12. Role-based write permissions, the visibility setting and confidential contracts (BR-7), enforced on every API, not only in the UI.
12a. Optimistic locking (`If-Match`) on updates and `Idempotency-Key` on creates ([ADR-0008](adr/0008-optimistic-locking-and-idempotency.md)).
13. An audit record for every create, update, user lifecycle change, sign-in, and document view.
14. Consistent email format validation and clear inline/API error reporting across all email fields (Login, Supplier, User).

**Added after MVP1** (detail in each spec and in `03`)

15. Notifications, reminders and escalations with a simulated email log ([CC-03](specs/CC-03-notifications.md)); run daily by a scheduler ([CC-14](specs/CC-14-production-hardening.md)).
16. Unified review cycles for initial approval, amendment and renewal, with delegation, return and resubmit, renewal outcome and notice proof ([CC-06](specs/CC-06-unified-review-cycle.md)).
17. Contract page, list filters, sort, CSV export, amendment register; supplier lifecycle, risk and Supplier 360 ([CC-07](specs/CC-07-contract-page-and-supplier-360.md)).
18. Document management for attachments, supplier compliance and the library, with text extraction ([CC-08](specs/CC-08-document-management.md)).
19. RAG clause search with citations and an MCP server ([CC-10](specs/CC-10-rag-and-mcp.md)); the Northstar Assistant ([CC-11](specs/CC-11-assistant-chatbot.md), [CC-13](specs/CC-13-assistant-demo-fixes.md)).
20. Portfolio overview dashboard, Phase 1 ([CC-12](specs/CC-12-portfolio-dashboard.md)).
21. Operational hardening: CI, Docker, configuration checks, logging, rate limits, security headers ([CC-14](specs/CC-14-production-hardening.md)); indexes, user lookup without email, OpenAPI error envelope ([CC-15](specs/CC-15-audit-phase2-cleanup.md)).
22. My reviews queue: a direct route to active review steps assigned to the signed-in user, reusing the visibility-safe Awaiting me bucket ([CC-18](specs/CC-18-supplier-values-and-review-queue.md)).

### Out of Scope

- Request intake, authoring, redlining and e-signature (see Non-Goals).
- Live ERP integration, real email or Teams delivery, SSO / corporate identity provider.
- Parallel (quorum) review steps, obligation tracking, certificate and insurance dates on contracts, division-level visibility.
- Portfolio overview Phase 2, cycle-time and trend reporting, OCR for scanned PDFs, redline compare.
- The full list, with sources, is in [10-Real-Simulated-Backlog.md](10-Real-Simulated-Backlog.md).

### Future Considerations

- **CC-16, CC-17 (audit Phase 2):** React Router with lazy routes, a split review service, and a durable job queue for extraction and embedding.
- **Simulated e-signature step**, then a real signature adapter.
- **AI-proposed contract fields on upload** (notice period, end date, auto-renewal, value) for a person to confirm (audit recommendation).
- **Pilot readiness:** SSO, object storage for files, a business-owner request form.

## Solution Design

### Business Rules

These are the single source of truth for tile logic. Every story and test refers to them by ID.

| ID | Rule |
|---|---|
| BR-1 | **Notice deadline** = `expiry_date − notice_period_days`. The system calculates it; it cannot be entered directly. It is recalculated when either input changes. |
| BR-2 | **Days to notice** = `notice_deadline − today`. "Today" is the calendar date in the business time zone `Europe/Luxembourg`. **[ASSUMPTION]** |
| BR-3 | **At risk**: the contract is not Expired or Terminated, `expiry_date ≥ today`, **and** days to notice ≤ 30. This includes contracts whose notice deadline has already passed but which have not yet expired. |
| BR-4 | **Due soon**: the contract is not Expired or Terminated **and** days to notice is between 31 and 90 (inclusive). |
| BR-5 | Due soon and At risk are **mutually exclusive**, so one contract is never counted in both. **[DECIDED 28 Nov 2026 by the business owner]** |
| BR-6 | **Awaiting me**: the contract has a review cycle `IN_REVIEW` whose active step (`IN_REVIEW`) is assigned to the signed-in user (CC-06 D1). This tile is independent of BR-3/BR-4, so a contract can be both At risk and Awaiting me. |
| BR-7 | **Visibility** is controlled by one setting, `VISIBILITY_MODE` (`SCOPED` by default, or `ALL`). Under `SCOPED`, a user is limited to contracts they own, created, review or hold the next action on; `PROCUREMENT` sees all non-confidential contracts (and confidential ones only if owner, creator or assigned reviewer); `ADMIN` sees all contracts including confidential ones. Under `ALL`, every signed-in user can read every non-confidential contract (confidential contracts remain restricted to `ADMIN`, owner, creator and assigned reviewers). Under `SCOPED` or for unauthorized confidential contracts, the API returns 404. Write permissions are role-based in both modes. |
| BR-8 | Tile counts, list, search and activity only ever include contracts visible under the active mode. Awaiting me is always personal. |
| BR-9 | **Current version** = the latest version with status `APPROVED`. If there is none, the latest `DRAFT` is shown with a "Not approved" warning. |
| BR-10 | Versions are **immutable**. A new upload gets the next version number. Earlier versions are kept, and a newly approved version marks the previously approved one as `SUPERSEDED`. |
| BR-11 | **No self-approval**: a contract's owner cannot be a reviewer on it or be delegated a step; the renewal final decision excludes the cycle's reviewers and Admin. Admin cannot decide review steps (`403 ADMIN_CANNOT_APPROVE`). |
| BR-12 | A contract whose expiry date is before today is shown as **Expired** and excluded from Due soon and At risk. |

### Functional Requirements

#### Access & identity

- FR-1: Users sign in with email and password against seeded user records. The session is a JWT bearer token that expires after 15 minutes (`900` s). **[DECIDED 28 Nov 2026]**
- FR-2: Every API (UI-facing and registration) checks the token and applies BR-7 on the server side.
- FR-3: The header shows the signed-in user's name and role.

#### Workspace – summary & list

- FR-4: Show three tiles, Due soon, Awaiting me and At risk, with counts per BR-3 to BR-8.
- FR-5: Clicking a tile filters the list to that bucket. Clicking it again clears the filter. One tile is active at a time.
- FR-6: The list shows the contract title, supplier, notice deadline and a bucket badge. The default sort is nearest notice deadline first; expired contracts go last.
- FR-7: The list is paged at 25 rows by server-side pagination. **[ASSUMPTION]**

#### Workspace – search

- FR-8: Search matches the contract reference, title or supplier name. Matching is case-insensitive and partial, and needs at least 2 characters.
- FR-9: Search combines with an active tile filter (AND).
- FR-10: Searching for fewer than 2 characters runs no search and shows a hint.
- FR-11: When nothing matches, the list shows "No contracts match '<term>'" and a Clear search action.

#### Workspace – contract detail

- FR-12: Selecting a contract shows:
  - the title and supplier
  - the current version label (e.g. "v3 · Approved version" or "v1 · Draft – not approved")
  - the owner (name, department)
  - the expiry date, notice deadline (with days remaining) and status
  - the next action (text, owner, due date)
  - the current review cycle and its steps (role, person, status)
  - the last 10 activity events
- FR-13: The detail panel shows **View source** and the review actions the user may take on the current cycle (open, assign steps, decide, delegate, resubmit). In MVP1 this was a greyed-out **Review contract** button; CC-06 replaced it.

#### View source

- FR-14: View source opens the current version's document inline in a read-only viewer: PDF is rendered via iframe and DOCX is previewed inline (`mammoth` + sanitization) with a **Download** action available for both.
- FR-15: The viewer shows a version selector listing all versions (number, status, uploaded by, date). Selecting an earlier version opens it, with a "Superseded – not the current version" banner.
- FR-16: Every document view writes an audit event (user, contract, version, time).

#### Supplier Management API

- FR-17: Create a supplier. Required: name, country (mandatory, validated against all 249 official ISO 3166-1 alpha-2 codes and stored as uppercase alpha-2; searchable country/code dropdown in the UI), category. Optional: ERP reference, contact name, contact email. A unique supplier code is generated (e.g. `SUP-0001`).
- FR-18: Reject a duplicate supplier: same name (case-insensitive) and same country, or an ERP reference that already exists (409).
- FR-19: List suppliers (search by name or code, filter by status, paged); get one supplier; update one; deactivate (status `INACTIVE`, no hard delete).
- FR-20: Only `PROCUREMENT` and `ADMIN` can create or update suppliers. Any signed-in user can read them.

#### Contract Creation API

- FR-21: Create a contract. Required: title, supplier ID (must be active), owner user ID, contract type, start date, expiry date, notice period in days (≥ 0). Optional: value, currency, next action (text, owner, due date), status (default `DRAFT`). A reference is generated (`NS-YYYY-NNNN`).
- FR-22: Validation:
  - `expiry_date > start_date`
  - the calculated notice deadline is on or after `start_date`
  - currency is ISO 4217 when a value is given
- FR-23: Update a contract's status, dates, owner, effective date, or next action. The notice deadline is recalculated (BR-1). Transitioning to `APPROVED`, `SIGNED`, or `ACTIVE` enforces a completed review cycle (all steps `APPROVED`), an `APPROVED` version, a signed copy (`is_signed=true`), and `effective_date` rules.
- FR-24: Upload a version: multipart, PDF or DOCX only, ≤ 20 MB, with `version_status=DRAFT` (direct `APPROVED` upload is rejected with `422 VERSION_APPROVAL_REQUIRES_REVIEW`). Uploading a non-signed `DRAFT` resets completed reviews of the affected roles (`contracts/reviews.py`); uploading a signed copy (`is_signed=true`) requires an approved cycle and an `APPROVED` version, and activates the contract. A SHA-256 checksum is stored. BR-10 applies.
- FR-25: Reviews run as **review cycles** (`/review-cycles`, CC-06, [ADR-0012](adr/0012-unified-review-cycle.md)): open a cycle (`INITIAL_APPROVAL`, `AMENDMENT` or `RENEWAL`), assign sequential steps for the required roles (Legal always; Finance above `FINANCE_REVIEW_THRESHOLD`; Security for IT, software and cloud), submit, and each reviewer approves, returns (category + reason) or rejects in turn. A fully approved cycle promotes the bound version to `APPROVED`. BR-11 applies. The `PUT /contracts/{id}/approvers` and `/approvers/decision` endpoints of MVP1 were removed in CC-06 (their tables were dropped in migration 0013).
- FR-26: Only `PROCUREMENT` and `ADMIN` can create contracts, update them and upload versions; the owner, Procurement or Admin open and submit cycles; only the reviewer of the active step decides it.
- FR-27: Every create, update, review decision, and failed permission attempt (`403` / SCOPED `404` as `PERMISSION_DENIED`) writes an append-only audit event.

#### User Management (`ADMIN` only) & Email Validation

- FR-28: Only `ADMIN` users can access the `Users` sidebar view and `/api/v1/admin/users` endpoints to search (`q` across name, email, department), filter (`role`, `active`), create, edit, reset passwords, and activate/deactivate users.
- FR-29: Email uniqueness is enforced case-insensitively (`uq_users_lower_email`), deactivated users immediately fail authentication/JWT checks, and admins cannot self-deactivate or remove their own `ADMIN` role. `USER_CREATED` and `USER_UPDATED` audit events are appended without logging passwords.
- FR-30: All email inputs (Login, Supplier `contact_email`, User `email`) enforce format validation on both frontend (inline accessible field errors) and backend (`ValidEmail` returning `422 VALIDATION_ERROR` with clean field-level messages).

### User Experience

Screen designs are in `07-Screen-Designs.md`:

- S1 Sign in
- S2 Workspace (default)
- S3 Workspace filtered and searched
- S4 View source
- S5 Empty, error and no-access states

The flows are in `06-Flows.md`. The layout follows the Northstar concept: tiles across the top, contract list on the left, detail in the centre, approvals and activity on the right.

### Edge Cases

| Scenario | Expected Behavior |
|---|---|
| Notice deadline exactly 30 days away | At risk (BR-3) |
| Notice deadline exactly 31 or 90 days away | Due soon (BR-4) |
| Notice deadline 91 days away | No bucket |
| Notice deadline passed, contract not yet expired | At risk, with "Notice deadline passed X days ago" in red |
| Contract expired | No bucket; "Expired" badge; listed last |
| User is a reviewer whose step is already `APPROVED` | Visible (BR-7), not Awaiting me (BR-6) |
| Contract has versions but none approved | Latest draft shown with "Not approved" warning |
| Contract has no versions | View source disabled with "No document uploaded" |
| No contracts registered yet | Tiles show 0; empty state "No contracts registered yet" |
| User opens a contract URL that does not exist (or, under SCOPED, one they cannot see) | "Contract not found" (API 404) |
| Notice period 0 days | Notice deadline = expiry date |

## Technical Considerations

### Constraints

- Stack, per the Northstar architecture: **React + TypeScript** (UI), **Python + FastAPI** (APIs), **PostgreSQL** (data & document bytes in `northstar.contract_version_files` behind a storage adapter, so object storage can replace it later).
- Build window: one weekend (Saturday: design and APIs; Sunday: UI, tests, demo). Deployment is not required.
- One authorization layer in FastAPI is used by every route (UI and registration), so RAG and MCP can reuse it later.

### Integration Points

- ERP supplier lookup: **simulated adapter** (`MockErpAdapter` over `backend/data/erp_suppliers.json`). An optional `erp_reference` must exist in the simulated master, and ERP wins on name and country ([ADR-0006](adr/0006-erp-optional-simulated-master.md)).
- Email reminder: not in MVP1.

### Data Requirements

- The entities are User, Supplier, Contract, ContractVersion, ContractVersionFile, ContractApproval, AuditEvent and IdempotencyKey (see `05-Data-Model.md`).
- Seed data is synthetic only; no real supplier documents are used.
- Audit events are append-only.

## Agent Execution Contract

This is included because the build may be done with coding agents (Claude Code) or by teammates who were not in the design session.

### Authoritative Sources

| Source | Path | Definitive for |
|---|---|---|
| Business rules (BR-1 to BR-12) in this PRD | `docs/01-PRD.md` | Tile logic, visibility, versioning. This source wins all conflicts. |
| Acceptance criteria | `docs/03-Acceptance-Criteria.md` | Done-ness and test cases |
| OpenAPI spec (generated from code) | `docs/openapi.yaml` | Endpoint paths, payloads, status codes |
| Data model | `docs/05-Data-Model.md` | Tables, enums, seed data |
| Screen designs | `docs/07-Screen-Designs.md` | Layout and labels. Visual details are illustrative. |

### Do Not Touch

| Path or system | Reason |
|---|---|
| Authorization dependency (`app/auth/`) bypasses | Every route must go through it. A route that skips it breaks BR-7 and the MVP3 RAG/MCP security model. |
| `audit_events` updates or deletes | The audit trail is append-only by design. |

### Requirement Verification Map

| Requirement | How it is verified | Who verifies |
|---|---|---|
| FR-1 to FR-3 | API tests: login OK / bad password / expired token; UI shows name and role | Automated |
| FR-4 to FR-7 | Seed-data tests: each seed contract lands in the expected bucket; counts match the SQL check | Automated |
| FR-8 to FR-11 | API and UI tests for search terms in the AC | Automated + QA |
| FR-12 and FR-13 | UI test: all fields present for a seed contract; Review button absent | QA |
| FR-14 to FR-16 | API test: file stream, 404 for an invisible contract, audit row written | Automated |
| FR-17 to FR-20 | Postman collection: create / duplicate / validation / role tests | Automated |
| FR-21 to FR-27 | Postman collection + pytest | Automated |

### Stop and Escalate

| Condition | Escalate to |
|---|---|
| A business rule conflicts with an acceptance criterion | Shripathi (product owner) |
| A request to change VISIBILITY_MODE, or to add exceptions to it | Shripathi → business owner |
| Weekend scope at risk (any P0 story not started by Sunday 10:00) | Shripathi |

## Dependencies & Risks

### Dependencies

| Dependency | Owner | Status | Impact if Delayed |
|---|---|---|---|
| Division-level visibility (OD-2) | Business owner | Open – SCOPED is the default | Add a division to contracts and extend `visibility_predicate` |
| Synthetic contract documents (PDF/DOCX, 3+ versions for one contract) | Shripathi | Done (seed C1 v1–v3) | – |
| Seed users per role | Dev team | Done (8 seed users) | – |

### Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Business expects to act (approve or review) in MVP1 | M | H | Closed: review cycles shipped in CC-06 |
| Open visibility exposes confidential terms, and users come to expect it | M | H | One `VISIBILITY_MODE` setting; SCOPED built and tested now; synthetic data only in MVP1 |
| Date edge cases (time zone, day boundaries) give wrong buckets | M | M | Single `today()` helper in the business TZ; boundary tests at 30/31/90/91 |
| Registering version status as `APPROVED` through the API is read as "approval without workflow" | M | M | Enforced in code: `POST /versions` accepts `DRAFT` only (`422 VERSION_APPROVAL_REQUIRES_REVIEW`); versions are promoted to `APPROVED` only when every step of the review cycle is `APPROVED` |
| Weekend time overrun on UI polish | H | M | Build APIs and tests first; the UI uses plain components |

## Timeline & Milestones (MVP1 weekend, kept for history)

| Milestone | Description | Target Date |
|---|---|---|
| Design sign-off | PRD, rules, screens approved by business owner | Sat 28 Nov 2026, midday |
| APIs + DB | Supplier and Contract APIs, seed script, Postman collection green | Sat 28 Nov 2026, evening |
| Workspace UI | Tiles, list, search, detail, View source | Sun 29 Nov 2026, midday |
| Verify + Demo | AC test pass, negative tests, demo script | Sun 29 Nov 2026, afternoon |

## Open Questions

Open questions and their owners are tracked in one place: [00-Discovery-and-Problem.md §6 Open decisions](00-Discovery-and-Problem.md#6-open-decisions) (delegation thresholds, division visibility, RETURNED reason, supplier code in search, real ERP, notification channel, At risk basis, time zone). Closed decisions are in [adr/](adr/).

Decided during MVP1 (later decisions are in the ADRs):

- [x] Due soon (31–90) and At risk (≤30) are separate buckets – 28 Nov 2026 (BR-5)
- [x] `VISIBILITY_MODE=SCOPED` by default; confidential contracts restricted to Admin, owner, creator and assigned approvers – [ADR-0001](adr/0001-visibility-scoped-and-confidential.md)
- [x] Review contract button shown greyed out with "Coming in MVP2" – 28 Nov 2026 (replaced by review cycles in CC-06)
- [x] Session expiry: 15-minute JWT (`expires_in: 900`) – 28 Nov 2026
- [x] DOCX is previewed inline (`mammoth` + sanitization) with Download (FR-14)
- [x] Edit rules, confidential unset, duplicate warning, simulated ERP – [ADR-0002](adr/0002-edit-rules-after-approval.md) to [ADR-0006](adr/0006-erp-optional-simulated-master.md)

## Appendix

### Related Documents

- `00-Discovery-and-Problem.md`, `adr/`, `specs/`, `02-User-Stories.md`, `03-Acceptance-Criteria.md`, `04-API-Spec.md`, `openapi.yaml`, `05-Data-Model.md`, `06-Flows.md`, `07-Screen-Designs.md`, `08-Solution-Design.md`, `10-Real-Simulated-Backlog.md`, `11-Environment-and-Runbook.md`
- Reference: Testleaf FDE Week 8 – Northstar Supplier Contract Management (brief)

### Revision History

| Version | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-11-28 | Shripathi Raman Radhakrishnan (with Claude) | Initial draft for business owner approval |
| 1.1 | 2026-11-28 | Shripathi Raman Radhakrishnan | Added Supplier/Contract Creation UI, Admin User Management UI/API (US-11), PostgreSQL `BYTEA` document storage, and unified email validation |
| 1.2 | 2026-11-29 | Shripathi Raman Radhakrishnan (with Claude, CC-02) | Problem statement moved to `00`; scope covers contract maintenance (CC-01), confidential contracts (D5) and the simulated ERP; open questions moved to `00` §6 |
| 2.0 | 2026-12-05 | Shripathi Raman Radhakrishnan (with Claude, CC-15) | Scope, non-goals, stories, business rules BR-6/BR-7/BR-11 and FR-13/23–27 brought up to CC-15; MVP1 detail kept where still true |
