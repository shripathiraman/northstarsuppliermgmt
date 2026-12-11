---
artifact: user-story
version: "1.3"
created: 2026-11-28
updated: 2026-12-11 (CC-18: My reviews queue)
status: implemented
---

# User Stories: Northstar Contract Workspace

**Epic (from the checklist):** As a user (Procurement / Legal / Finance), I want to see all my contracts grouped by Due soon, Awaiting me and At risk, with details such as owner, deadlines and next action, so that I can act before notice deadlines are missed.

The epic started as 11 MVP1 stories (US-1 to US-11): six workspace stories, four registration stories and one
`ADMIN`-only user management story. Each later change spec added one story (US-12 to US-25). US-1 to US-12 are
written out below. From US-13 on, the story is the user statement in the table plus its acceptance criteria in `03`;
it is not repeated here. Priority and size were not set for US-13 onwards ("–").

Each story links to its section in [03-Acceptance-Criteria.md](03-Acceptance-Criteria.md), the only place acceptance criteria live ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)). Business rules (BR-n) are defined in [01-PRD.md](01-PRD.md); the business context is in [00-Discovery-and-Problem.md](00-Discovery-and-Problem.md).

| ID | Title | Persona | Priority | Size | Depends on |
|---|---|---|---|---|---|
| US-1 | Sign in and see contracts | Any internal user | P0 | M | – |
| US-2 | Status summary tiles | Contract stakeholder | P0 | M | US-1, US-8 |
| US-3 | Contract list | Contract stakeholder | P0 | S | US-1 |
| US-4 | Search contracts | Contract stakeholder | P0 | S | US-3 |
| US-5 | Contract detail panel | Contract stakeholder | P0 | M | US-3, US-10 |
| US-6 | View source document | Contract stakeholder | P0 | M | US-9 |
| US-7 | Supplier Management (UI + API) | Procurement coordinator | P0 | S | – |
| US-8 | Contract Creation (UI + API) | Procurement coordinator | P0 | M | US-7 |
| US-9 | Document Versions (UI + API) | Procurement coordinator | P0 | M | US-8 |
| US-10 | Approver Management (UI + API) – since CC-06 the review steps of a review cycle (US-16) | Procurement coordinator | P0 | S | US-8 |
| US-11 | Admin User Management (UI + API) | Admin | P1 | M | US-1 |
| US-12 | Notifications, renewal reminders and simulated email log (CC-03) | Any internal user; Procurement & Admin for escalation | P1 | M | US-10, US-2 |
| US-13 | ~~Renewal workflow and review UI (CC-04)~~ – superseded by US-16 | Owner, Procurement | – | – | – |
| US-16 | [Unified review cycle: initial approval, amendment and renewal (CC-06)](03-Acceptance-Criteria.md#us-16-unified-reviewcycle-workflow-cc-06-adr-0012) – as a contract owner I submit one cycle and reviewers decide in sequence, so that every approval, amendment and renewal follows the same controlled path | Owner, Procurement, Legal, Finance, Security | – | – | US-8, US-9 |
| US-17 | [Contract page and findability (CC-07)](03-Acceptance-Criteria.md#us-17-contract-page-and-findability-cc-07) – as a stakeholder I open a contract by link, filter, sort and export the list, so that I find the right contract fast | Any internal user | – | – | US-3, US-5 |
| US-18 | [Supplier 360 and lifecycle (CC-07)](03-Acceptance-Criteria.md#us-18-supplier-360-and-lifecycle-cc-07-adr-0013) – as Procurement I onboard, block and rate suppliers and see one supplier page, so that blocked suppliers get no new commitments | Procurement, Admin | – | – | US-7 |
| US-19 | [Document management and text extraction (CC-08)](03-Acceptance-Criteria.md#us-19-document-management-and-text-extraction-cc-08-adr-0014) – as Procurement I keep attachments, supplier compliance documents and the library in one place with versions and expiry reminders | Procurement, owners | – | – | US-9, US-18 |
| US-20 | [Contract knowledge assistant: RAG with citations (CC-10)](03-Acceptance-Criteria.md#us-20-contract-knowledge-assistant-rag-with-citations-cc-10-adr-0015-adr-0016) – as a stakeholder I ask a clause question and get an answer with numbered citations from documents I may see | Any internal user | – | – | US-19 |
| US-21 | [MCP tools and confirmation gate (CC-10)](03-Acceptance-Criteria.md#us-21-mcp-tools-and-confirmation-gate-cc-10-adr-0017) – as a power user I use Northstar from Claude through read tools; a renewal starts only after I confirm | Procurement, power users | – | – | US-16, US-20 |
| US-22 | [Northstar Assistant chatbot (CC-11, CC-13)](03-Acceptance-Criteria.md#us-22-northstar-assistant-chatbot-cc-11-adr-0018) – as a user I ask follow-up questions in a chat panel and get live data answers, never actions | Any internal user | – | – | US-20 |
| US-23 | [Portfolio overview dashboard (CC-12)](03-Acceptance-Criteria.md#us-23-portfolio-overview-dashboard-cc-12-adr-0019) – as a manager I see where the portfolio stands on one page, so that I know what needs action | Any internal user | – | – | US-2 |
| US-24 | [Operational hardening (CC-14, CC-15)](03-Acceptance-Criteria.md#us-24-operational-hardening-cc-14-adr-0020) – as the operator I run Northstar with CI, containers, limits, logs and a daily job, so that it is safe to pilot | Engineering, operations | – | – | – |
| US-25 | [My reviews queue (CC-18)](03-Acceptance-Criteria.md#us-25-my-reviews-queue-cc-18) – as a reviewer I open a personal queue of the decisions waiting for me, so that I can find and complete review work quickly | Any reviewer | – | – | US-16 |

Build order: US-7 → US-8 → US-9 / US-10 → US-1 → US-3 → US-2 → US-4 → US-5 → US-6

---

## US-1: Sign in and see contracts

### Story Header

| Field | Value |
|---|---|
| ID | US-1 |
| Title | Sign in and see contracts |
| Persona | Any internal user (Procurement, Legal, Finance, Security, Business owner) |
| Priority | P0 |
| Epic/Feature | Contract Workspace |
| Estimate | M |

### User Story Statement

**As an** internal user, **I want** to sign in with my own identity, **so that** my tiles and Awaiting me reflect my own work, and access can be narrowed later without rework.

### Context & Background

`VISIBILITY_MODE=SCOPED` is enabled by default, limiting each user to contracts they own, created, approve, or hold the next action on (while `PROCUREMENT` sees all non-confidential contracts and `ADMIN` sees all contracts including confidential ones). `VISIBILITY_MODE=ALL` remains available as a configuration option, and confidential contracts remain restricted in both modes.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-1 Sign in and visibility](03-Acceptance-Criteria.md#us-1-sign-in-and-visibility). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Design Notes

- S1 Sign in screen; S5 states (invalid login, session expired).

### Technical Notes

- JWT bearer token, 15 minutes (`900` s). The visibility filter (BR-7) is one SQL predicate behind `VISIBILITY_MODE` (`SCOPED` by default, or `ALL`).

### Dependencies

| Dependency | Type | Status |
|---|---|---|
| Seed users per role | Data | To do |

### Out of Scope

- SSO, self-service forgot-password flow.

---

## US-2: Status summary tiles

### Story Header

| Field | Value |
|---|---|
| ID | US-2 |
| Title | Status summary tiles (Due soon / Awaiting me / At risk) |
| Persona | Contract stakeholder |
| Priority | P0 |
| Epic/Feature | Contract Workspace |
| Estimate | M |

### User Story Statement

**As a** contract stakeholder, **I want** status tiles with counts for Due soon, Awaiting me and At risk, **so that** I know at a glance where my attention is needed before a notice deadline is missed.

### Context & Background

This is the core of the epic, and it replaces the Excel date tracker. The bucket rules are BR-3 to BR-8.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-2 Status summary tiles](03-Acceptance-Criteria.md#us-2-status-summary-tiles). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Design Notes

- Tiles across the top of S2. The active tile is highlighted. A count of 0 still shows the tile.

### Technical Notes

- `GET /api/v1/workspace/summary`. Counts come from the same query as `GET /contracts?bucket=` so they always agree.

### Dependencies

| Dependency | Type | Status |
|---|---|---|
| US-8 contracts with dates, US-10 approvers | Story | To do |
| Business owner sign-off on BR-3/BR-4/BR-5 | Decision | Pending |

### Out of Scope

- Alerts or email for due contracts.

### Open Questions

- [ ] Exclusive buckets (31–90 vs ≤30) – confirm.

---

## US-3: Contract list

### Story Header

| Field | Value |
|---|---|
| ID | US-3 |
| Title | Contract list sorted by notice urgency |
| Persona | Contract stakeholder |
| Priority | P0 |
| Epic/Feature | Contract Workspace |
| Estimate | S |

### User Story Statement

**As a** contract stakeholder, **I want** a list of my contracts sorted by nearest notice deadline, **so that** the most urgent contracts are always at the top.

### Context & Background

This is the left column of the workspace. Without a filter it shows every visible contract.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-3 Contract list](03-Acceptance-Criteria.md#us-3-contract-list). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Design Notes

- S2 left column. The selected row is highlighted. The first row is selected by default.

### Technical Notes

- `GET /api/v1/contracts?page=&size=25&sort=notice_deadline`.

### Dependencies

| Dependency | Type | Status |
|---|---|---|
| US-1 | Story | To do |

### Out of Scope

- Column sorting by the user, export to Excel.

---

## US-4: Search contracts

### Story Header

| Field | Value |
|---|---|
| ID | US-4 |
| Title | Search by contract reference, title or supplier |
| Persona | Contract stakeholder |
| Priority | P0 |
| Epic/Feature | Contract Workspace |
| Estimate | S |

### User Story Statement

**As a** contract stakeholder, **I want** to search by contract reference, title or supplier name, **so that** I can open a specific contract without browsing the whole list.

### Context & Background

The search box sits in the header. Clause search is deliberately deferred until RAG is built.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-4 Search](03-Acceptance-Criteria.md#us-4-search). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Design Notes

- S3 shows the filtered and searched state. The empty state comes with a "Clear search" action.

### Technical Notes

- `GET /api/v1/contracts?q=`. Uses ILIKE on reference, title and supplier name; minimum 2 characters; 300 ms debounce in the UI.

### Dependencies

| Dependency | Type | Status |
|---|---|---|
| US-3 | Story | To do |

### Out of Scope

- Clause and full-text document search (after RAG).

---

## US-5: Contract detail panel

### Story Header

| Field | Value |
|---|---|
| ID | US-5 |
| Title | Contract detail: owner, dates, status, next action, approvals, activity |
| Persona | Contract stakeholder |
| Priority | P0 |
| Epic/Feature | Contract Workspace |
| Estimate | M |

### User Story Statement

**As a** contract stakeholder, **I want** to see a contract's owner, key dates, status, next action, approvals and recent activity on one panel, **so that** I know what happens next and who is responsible without chasing people on Teams.

### Context & Background

This answers the brief's "Ownership is nowhere" problem.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-5 Contract detail](03-Acceptance-Criteria.md#us-5-contract-detail). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Design Notes

- S2 centre and right columns.

### Technical Notes

- `GET /api/v1/contracts/{id}` and `GET /api/v1/contracts/{id}/activity?limit=10`.

### Dependencies

| Dependency | Type | Status |
|---|---|---|
| US-10 approvers, US-9 versions | Story | To do |

### Out of Scope

- Editing any field from the UI; the Review contract action (MVP2).

---

## US-6: View source document

### Story Header

| Field | Value |
|---|---|
| ID | US-6 |
| Title | View the approved source document and its earlier versions |
| Persona | Contract stakeholder |
| Priority | P0 |
| Epic/Feature | Contract Workspace |
| Estimate | M |

### User Story Statement

**As a** contract stakeholder, **I want** to open the approved source document, and earlier versions if needed, **so that** I always work from the right version and never review an outdated draft.

### Context & Background

The brief's "wrong version risk" incident: Legal reviewed an older draft while Finance priced a newer one.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-6 View source](03-Acceptance-Criteria.md#us-6-view-source). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Design Notes

- S4 viewer with a version selector.

### Technical Notes

- `GET /api/v1/contracts/{id}/versions` and `GET /api/v1/contracts/{id}/versions/{versionId}/file`. The file streams with `Content-Disposition: inline`, and its access is checked through BR-7.

### Dependencies

| Dependency | Type | Status |
|---|---|---|
| US-9 | Story | To do |
| Synthetic PDF samples | Data | To do |

### Out of Scope

- Annotation, comparing versions. (DOCX inline preview via `mammoth` + download is implemented in `DocumentViewer`.)

---

## US-7: Supplier Management (UI + API)

### Story Header

| Field | Value |
|---|---|
| ID | US-7 |
| Title | Register, edit, and maintain suppliers through UI and API |
| Persona | Procurement coordinator / Admin |
| Priority | P0 |
| Epic/Feature | Supplier Management (UI + API) |
| Estimate | S |

### User Story Statement

**As a** Procurement coordinator, **I want** to register, edit, search, and deactivate suppliers through the Suppliers screen and API, **so that** every contract is linked to one validated supplier record instead of a name typed differently in each spreadsheet.

**Extended stories (CC-01 backlog B3, [ADR-0006](adr/0006-erp-optional-simulated-master.md)):**

- **As a** Procurement coordinator, **I want** to look a supplier up in the ERP supplier master and copy its details into the form, **so that** supplier IDs, names and countries match the official master (Q55).
- **As a** Procurement coordinator, **I want** to still enter a supplier by hand when it is not in ERP or ERP is down, and see it marked **Unverified**, **so that** onboarding is not blocked but unverified records are visible (Q40, Q56).
- **As a** Procurement coordinator, **I want** to be told when ERP is unavailable and retry, **so that** a failed lookup is never mistaken for "supplier does not exist" (Q80).

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-7 Supplier management](03-Acceptance-Criteria.md#us-7-supplier-management). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Technical Notes

- Endpoints: POST, GET (list), GET {id} and PATCH /api/v1/suppliers. Deactivating means PATCH status=INACTIVE. There is no DELETE.
- UI: `SuppliersView` & `QuickSupplierModal` (Create / Edit / Activate / Deactivate for `PROCUREMENT`/`ADMIN`, featuring a searchable 249-country ISO 3166-1 alpha-2 dropdown filterable by code or country name plus inline mandatory/ISO country and `contact_email` validation).

### Out of Scope

- Live ERP integration and background sync (the ERP is simulated – Q79, Q81).

---

## US-8: Contract Creation (UI + API)

### Story Header

| Field | Value |
|---|---|
| ID | US-8 |
| Title | Register a contract through the Contract Creation wizard and API |
| Persona | Procurement coordinator / Admin |
| Priority | P0 |
| Epic/Feature | Contract Creation (UI + API) |
| Estimate | M |

### User Story Statement

**As a** Procurement coordinator, **I want** to register a contract with its supplier, owner, key dates and next action through the wizard or API, **so that** it appears in the workspace with the correct notice deadline.

**Extended stories (item 7, D5, CC-01):**

- **As a** Procurement coordinator, **I want** to edit a contract's details after creation, **so that** wrong dates, owners or next actions can be fixed (Q07, Q60) – while an approved contract's dates and commercial terms stay locked until an amendment (Q49, [ADR-0002](adr/0002-edit-rules-after-approval.md)).
- **As a** Procurement coordinator, **I want** to resume a contract whose setup I did not finish (no document or no approvers) and to go **Back** between wizard steps, **so that** an interrupted setup is completed instead of re-created (Q64).
- **As a** Procurement coordinator, **I want** to be warned about a possible duplicate contract for the same supplier before I create one, and confirm it is not a duplicate, **so that** two divisions do not contract the same service unknowingly (Q14, Q34, [ADR-0005](adr/0005-duplicate-warning-not-block.md)).
- **As a** Procurement coordinator, **I want** to choose a contract category (pre-filled from the supplier), **so that** category-specific reviews can be routed later (Q13, Q53).
- **As a** Procurement coordinator, **I want** to record the legacy SharePoint location as a reference only, **so that** people can trace the old folder without mistaking it for the controlled copy (Q53, Q56, [ADR-0009](adr/0009-legacy-sharepoint-link-reference-only.md)).
- **As a** Procurement coordinator, **I want** to mark a contract confidential, **so that** only its owner, assigned reviewers and Admin can see it (Q59) – and **as an** Admin, **I want** to be the only one who can remove that flag ([ADR-0004](adr/0004-confidential-unset-admin-only.md)).

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-8 Contract creation](03-Acceptance-Criteria.md#us-8-contract-creation). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Technical Notes

- POST, PATCH and GET /api/v1/contracts. `notice_deadline` is read-only in the API.
- UI: 3-step `CreateContractWizard` (Contract Details → Document Upload → Assign Approvers).

### Out of Scope

- Automated workflow transitions, amendments and renewals.

---

## US-9: Document Versions (UI + API)

### Story Header

| Field | Value |
|---|---|
| ID | US-9 |
| Title | Upload contract document versions through the wizard, the detail panel and the API |
| Persona | Procurement coordinator |
| Priority | P0 |
| Epic/Feature | Contract Creation and maintenance (UI + API) |
| Estimate | M |

### User Story Statement

**As a** Procurement coordinator, **I want** to upload document versions to a contract through an API, **so that** the workspace always shows the approved version and keeps every earlier one.

**Extended story (CC-01 T2):**

- **As a** Procurement coordinator, **I want** to upload a new version from the contract detail panel and be told first how many completed reviews it will reset, **so that** redlined drafts replace the old one without hiding the change from reviewers (Q23, Q48, Q49).

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-9 Document versions](03-Acceptance-Criteria.md#us-9-document-versions). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Technical Notes

- Multipart POST `/api/v1/contracts/{id}/versions`. Stores the SHA-256 checksum, size and MIME type. PostgreSQL storage adapter (`northstar.contract_version_files`).

### Out of Scope

- Deleting versions, OCR, text extraction (RAG later).

---

## US-10: Approver Management (UI + API)

### Story Header

| Field | Value |
|---|---|
| ID | US-10 |
| Title | Assign and manage approvers through the wizard, the Approvals panel and the API |
| Persona | Procurement coordinator |
| Priority | P0 |
| Epic/Feature | Contract Creation and maintenance (UI + API) |
| Estimate | S |

### User Story Statement

**As a** Procurement coordinator, **I want** to assign approvers (Procurement, Legal, Finance, Security) to a contract through an API, **so that** each reviewer sees in "Awaiting me" which contracts need them.

**Extended story (CC-01 T3):**

- **As a** Procurement coordinator, **I want** to add, replace or remove pending approvers after creation, while approvers who already decided stay locked, **so that** a reviewer on leave can be replaced without losing recorded decisions (Q16, Q61).

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-10 Approver assignment and approval controls](03-Acceptance-Criteria.md#us-10-approver-assignment-and-approval-controls). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Technical Notes

- `PUT /contracts/{id}/approvers` diff-updates the approver list in place, preserves retained row IDs and existing `DONE`/`RETURNED` decisions, rejects removing an approver who has already decided (`DONE`/`RETURNED`) with `409 DECIDED_APPROVER_LOCKED`, locks edits on `SIGNED`/`ACTIVE`/`TERMINATED` contracts (`422 APPROVALS_LOCKED`), and records `previous`/`current`/`added`/`removed`/`updated` snapshots in `APPROVERS_ASSIGNED`.
- `POST /contracts/{id}/approvers/decision` lets an assigned approver submit `DONE` or `RETURNED` (recording `APPROVAL_DECIDED` with `previous_status` and `version_no`).

### Out of Scope

- UI-driven approve/return workflow button (MVP2) and renewal/exit decision records.

---

## US-11: Admin User Management (UI + API)

### Story Header

| Field | Value |
|---|---|
| ID | US-11 |
| Title | Search, create, edit, and activate/deactivate internal users (ADMIN only) |
| Persona | Admin |
| Priority | P1 |
| Epic/Feature | User Management (`ADMIN` only) |
| Estimate | M |

### User Story Statement

**As an** Admin, **I want** to search existing users, create new users, edit their profile/role/password, and activate or deactivate accounts from an Admin-only Users screen and API, **so that** team access stays current without database scripts.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-11 Admin user management and email validation](03-Acceptance-Criteria.md#us-11-admin-user-management-and-email-validation). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Technical Notes

- Endpoints: `GET /api/v1/admin/users`, `POST /api/v1/admin/users`, `GET /api/v1/admin/users/{id}`, `PATCH /api/v1/admin/users/{id}`.
- UI: `UsersView` & `UserModal` accessible from `Sidebar` only when `user.role === "ADMIN"`. Inline + API email format validation shared across all forms.

### Out of Scope

- Self-service password reset, SSO / corporate IdP integration.

---

## US-12: Notifications, renewal reminders and simulated email log (CC-03)

**As an** approver, contract owner or Procurement / Admin user, **I want** to be told in the app (and by a simulated email) when a review is assigned to me, when my contract is returned, when a notice deadline is 90 / 60 / 30 days away, and – for Procurement and Admin – every Monday while a contract is at risk or a review is overdue, **so that** I act before the notice deadline instead of watching the tiles.

### Acceptance Criteria

See [03-Acceptance-Criteria.md – US-12 In-app notifications and simulated email log (CC-03)](03-Acceptance-Criteria.md#us-12-in-app-notifications-and-simulated-email-log-cc-03). Acceptance criteria live only there ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

### Technical Notes

- Endpoints: `GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`, `POST /api/v1/notifications/run-reminders`, `GET /api/v1/email-log`.
- UI: `NotificationBell` in the header; `EmailLogPage` from the sidebar. Decision: [ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md).

### Out of Scope

- Real email / Teams delivery, notification preferences and digests, a background scheduler, delegation routing (V2).
