---
artifact: user-story
version: "1.1"
created: 2026-11-28
status: implemented
---

# User Stories: Northstar Contract Workspace – MVP1

**Epic (from the checklist):** As a user (Procurement / Legal / Finance), I want to see all my contracts grouped by Due soon, Awaiting me and At risk, with details such as owner, deadlines and next action, so that I can act before notice deadlines are missed.

The epic is split into 11 stories:

- six workspace stories (UI + read API)
- four registration stories (UI + write API)
- one `ADMIN`-only user management story (UI + API)

Each story lists its headline acceptance criteria. The full positive / negative / exception / permission scenarios are in `03-Acceptance-Criteria.md`. Business rules (BR-n) are defined in `01-PRD.md`.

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
| US-9 | Document Version Upload (UI + API) | Procurement coordinator | P0 | M | US-8 |
| US-10 | Approver Assignment (UI + API) | Procurement coordinator | P0 | S | US-8 |
| US-11 | Admin User Management (UI + API) | Admin | P1 | M | US-1 |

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

### Acceptance Criteria (headline)

- **AC-1.1** Given a seeded user with valid credentials, when they sign in, then the workspace opens and shows their name and role.
- **AC-1.2** Given `VISIBILITY_MODE=SCOPED` (default), when a user loads the workspace, then only their visible contracts are listed (6 non-confidential contracts for Procurement, 7 total for Admin, and personal scope for others), and Awaiting me counts only their own approvals. (Under `VISIBILITY_MODE=ALL`, all 6 non-confidential contracts plus any assigned confidential contracts are listed.)
- **AC-1.3** Given any user, when they request a contract ID that does not exist, then the API returns 404 "Contract not found".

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

### Acceptance Criteria (headline)

- **AC-2.1** Given the seed data and today = 28 Nov 2026, when Procurement user Meera opens the workspace, then the tiles show Due soon 3, Awaiting me 2, At risk 1.
- **AC-2.2** Given a contract with notice deadline exactly 30 days away, then it counts as At risk and not as Due soon.
- **AC-2.3** Given the At risk tile, when the user clicks it, then the list shows only At risk contracts and the tile shows as active; clicking it again clears the filter.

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

### Acceptance Criteria (headline)

- **AC-3.1** Given visible contracts, when the workspace loads, then each row shows the title, supplier, notice deadline and bucket badge, sorted by notice deadline ascending, with expired contracts last.
- **AC-3.2** Given more than 25 visible contracts, then the list loads 25 at a time and offers the next page.
- **AC-3.3** Given a user with no visible contracts, then the list shows "No contracts assigned to you yet".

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

### Acceptance Criteria (headline)

- **AC-4.1** Given visible contract "Apex IT Services – Support Renewal", when the user types "apex", then that contract is listed.
- **AC-4.2** Given the At risk tile is active, when the user searches "orbit", then only At risk contracts matching "orbit" are listed.
- **AC-4.3** Given VISIBILITY_MODE=SCOPED, when a contract the user cannot see matches the term, then it is not returned.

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

### Acceptance Criteria (headline)

- **AC-5.1** Given the user selects Apex IT Services, then the panel shows: the owner Kavya Rao (IT Operations), the expiry, the notice deadline with days remaining, the status, the next action with its owner, the approvals with their status, and the last 10 activity events.
- **AC-5.2** Given a contract whose notice deadline has passed but which has not expired, then the notice deadline shows in red as "passed N days ago".
- **AC-5.3** Given MVP1, then the Review contract button is shown greyed out with the tooltip "Coming in MVP2", and clicking it does nothing.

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

### Acceptance Criteria (headline)

- **AC-6.1** Given Apex has v1 (superseded), v2 (superseded) and v3 (approved), when the user clicks View source, then v3 opens, labelled "v3 · Approved version".
- **AC-6.2** Given the viewer is open, when the user selects v1, then v1 opens with the banner "Superseded – not the current version".
- **AC-6.3** Given any document view, then an audit event "Document viewed v3" is recorded with the user and time.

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

### Acceptance Criteria (headline)

- **AC-7.1** Given a Procurement token and valid data, when POST /suppliers is called, then 201 is returned with a generated code `SUP-nnnn`.
- **AC-7.2** Given a supplier with the same name and country exists, then 409 `SUPPLIER_DUPLICATE` is returned.
- **AC-7.3** Given a Legal token, when POST /suppliers is called, then 403 is returned.

### Technical Notes

- Endpoints: POST, GET (list), GET {id} and PATCH /api/v1/suppliers. Deactivating means PATCH status=INACTIVE. There is no DELETE.
- UI: `SuppliersView` & `QuickSupplierModal` (Create / Edit / Activate / Deactivate for `PROCUREMENT`/`ADMIN`, featuring a searchable 249-country ISO 3166-1 alpha-2 dropdown filterable by code or country name plus inline mandatory/ISO country and `contact_email` validation).

### Out of Scope

- ERP sync.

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

### Acceptance Criteria (headline)

- **AC-8.1** Given valid data with expiry 31 Mar 2027 and a notice period of 60 days, when POST /contracts is called, then 201 is returned with reference `NS-2026-nnnn` and notice deadline 30 Jan 2027.
- **AC-8.2** Given expiry_date ≤ start_date, then 422 `INVALID_DATE_RANGE` is returned.
- **AC-8.3** Given an INACTIVE supplier, then 422 `SUPPLIER_INACTIVE` is returned.

### Technical Notes

- POST, PATCH and GET /api/v1/contracts. `notice_deadline` is read-only in the API.
- UI: 3-step `CreateContractWizard` (Contract Details → Document Upload → Assign Approvers).

### Out of Scope

- Automated workflow transitions.

---

## US-9: Document Version Upload API

### Story Header

| Field | Value |
|---|---|
| ID | US-9 |
| Title | Upload contract document versions through the API |
| Persona | Procurement coordinator |
| Priority | P0 |
| Epic/Feature | Contract Creation (API only) |
| Estimate | M |

### User Story Statement

**As a** Procurement coordinator, **I want** to upload document versions to a contract through an API, **so that** the workspace always shows the approved version and keeps every earlier one.

### Acceptance Criteria (headline)

- **AC-9.1** Given a contract with v1 and v2, when a PDF is uploaded as `DRAFT`, then v3 is created, and v1 and v2 remain unchanged.
- **AC-9.2** Given v3 is `DRAFT` and all assigned approvers submit `DONE` via `POST /approvers/decision`, then v3 becomes `APPROVED` and any earlier `APPROVED` version becomes `SUPERSEDED` (direct upload as `APPROVED` returns `422 VERSION_APPROVAL_REQUIRES_REVIEW`).
- **AC-9.3** Given a `.exe` file or a file over 20 MB, then 415 or 413 is returned and no version is created.

### Technical Notes

- Multipart POST `/api/v1/contracts/{id}/versions`. Stores the SHA-256 checksum, size and MIME type. PostgreSQL storage adapter (`northstar.contract_version_files`).

### Out of Scope

- Deleting versions, OCR, text extraction (RAG later).

---

## US-10: Approver Assignment API

### Story Header

| Field | Value |
|---|---|
| ID | US-10 |
| Title | Assign approvers to a contract through the API |
| Persona | Procurement coordinator |
| Priority | P0 |
| Epic/Feature | Contract Creation (API only) |
| Estimate | S |

### User Story Statement

**As a** Procurement coordinator, **I want** to assign approvers (Procurement, Legal, Finance, Security) to a contract through an API, **so that** each reviewer sees in "Awaiting me" which contracts need them.

### Acceptance Criteria (headline)

- **AC-10.1** Given valid approvers, when PUT /contracts/{id}/approvers is called, then 200 is returned and each pending approver's Awaiting me count goes up by 1.
- **AC-10.2** Given the contract owner is in the approver list, then 422 `SELF_APPROVAL_NOT_ALLOWED` is returned (BR-11).
- **AC-10.3** Given the same user appears twice, then 422 `DUPLICATE_APPROVER` is returned.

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

### Acceptance Criteria (headline)

- **AC-11.1** Given an `ADMIN` user, when they open the `Users` tab or call `/api/v1/admin/users`, then they can search (`q`), filter by `role` and `active`, and page results; non-admin roles do not see the tab and receive `403 FORBIDDEN` on `/api/v1/admin/users`.
- **AC-11.2** Given valid user details (including validated email format and ≥8-char password), when creating or updating a user, then email uniqueness is enforced case-insensitively (`409 USER_EMAIL_DUPLICATE`) and `USER_CREATED`/`USER_UPDATED` audit events are logged without exposing secrets.
- **AC-11.3** Given an Admin editing their own account, attempts to deactivate themselves or remove their `ADMIN` role are blocked (`409 SELF_DEACTIVATION_FORBIDDEN` / `SELF_ROLE_CHANGE_FORBIDDEN`).

### Technical Notes

- Endpoints: `GET /api/v1/admin/users`, `POST /api/v1/admin/users`, `GET /api/v1/admin/users/{id}`, `PATCH /api/v1/admin/users/{id}`.
- UI: `UsersView` & `UserModal` accessible from `Sidebar` only when `user.role === "ADMIN"`. Inline + API email format validation shared across all forms.

### Out of Scope

- Self-service password reset, SSO / corporate IdP integration.
