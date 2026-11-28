---
artifact: acceptance-criteria
version: "1.1"
created: 2026-11-28
status: implemented
---

# Acceptance Criteria: Northstar Contract Workspace – MVP1

## Story Context

These criteria cover the eleven MVP1 stories (`02-User-Stories.md`): workspace visibility (`US-1`–`US-6`), supplier & contract registration (`US-7`–`US-10`), and `ADMIN`-only user management + unified email validation (`US-11`). MVP1 has no approval/return workflow or clause search. Business rules BR-1 to BR-12 are defined in `01-PRD.md`.

**Test baseline.** Every scenario below assumes:

- **today = 28 Nov 2026** (business time zone Europe/Luxembourg)
- the **seed data set** in `05-Data-Model.md` §Seed data

Expected counts per user under that seed:

**MVP1: VISIBILITY_MODE=ALL** (decided 28 Nov 2026). Every user sees all 6 contracts, with **Due soon 3 and At risk 1**. Awaiting me is personal:

| User | Role | Awaiting me |
|---|---|---|
| Meera Iyer | PROCUREMENT | 2 (C2, C3) |
| Daniel Weber | LEGAL | 2 (C1, C2) |
| Sofia Marques | FINANCE | 2 (C1, C4) |
| Lucas Klein | SECURITY | 1 (C3) |
| Kavya Rao | BUSINESS_OWNER | 0 |
| Tom Becker | BUSINESS_OWNER | 0 |
| Nina Patel | LEGAL | 0 |

**Under VISIBILITY_MODE=SCOPED (built, switched off).** These counts are used by the scenarios marked [SCOPED]:

| User | Visible contracts | Due soon | Awaiting me | At risk |
|---|---|---|---|---|
| Meera (Procurement) | 6 (all) | 3 | 2 | 1 |
| Daniel (Legal) | 2 (C1, C2) | 1 | 2 | 1 |
| Sofia (Finance) | 3 (C1, C4, C5) | 2 | 2 | 0 |
| Lucas (Security) | 1 (C3) | 1 | 1 | 0 |
| Kavya (Owner) | 3 (C1, C3, C4) | 3 | 0 | 0 |
| Tom (Owner) | 3 (C2, C5, C6) | 0 | 0 | 1 |
| Nina (Legal) | 0 | 0 | 0 | 0 |

Scenario types: **P** = positive, **N** = negative (invalid input), **E** = exception (edge case or system failure), **S** = permission / security, **NF** = non-functional.

---

## US-1 Sign in and visibility

### Happy Path

**AC-1.1 (P) Successful sign-in**
**Given** Meera Iyer is a seeded user with a valid password
**When** she signs in
**Then** the workspace opens and the header shows "Meera Iyer · Procurement"

**AC-1.2 (S) [SCOPED] Approver sees only their contracts**
**Given** Daniel Weber (Legal) is an approver on C1 and C2 only
**When** the workspace loads
**Then** exactly C1 and C2 are listed, and no other contract appears in the list, the tiles or the activity

**AC-1.3 (S) Procurement sees all contracts**
**Given** Meera Iyer has role PROCUREMENT
**When** the workspace loads
**Then** all 6 seed contracts are listed

### Error States

**AC-1.4 (N) Wrong password**
**Given** a seeded user
**When** they sign in with a wrong password
**Then** the message "Email or password is incorrect" is shown, no token is issued, and the message does not reveal whether the email exists

**AC-1.5 (E) Expired session**
**Given** a token older than 15 minutes
**When** the user performs any action
**Then** the API returns 401, and the UI returns to sign-in with "Your session has expired – please sign in again"

**AC-1.6 (S) [SCOPED] Direct access to a contract that is not visible**
**Given** Daniel Weber is signed in
**When** he calls `GET /api/v1/contracts/{C5 id}`
**Then** the API returns 404 `CONTRACT_NOT_FOUND`, the same response as for a non-existent ID

**AC-1.8 (P) MVP1 – everyone sees all contracts**
**Given** VISIBILITY_MODE=ALL
**When** any seeded user (e.g. Daniel, Nina) loads the workspace
**Then** all 6 contracts are listed; `GET /contracts/{C5}` and its file return 200 for Daniel

**AC-1.9 (S) The mode is a server setting only**
**Given** any user
**When** they send `?visibility=ALL` or a similar parameter or header
**Then** it is ignored; only the server's `VISIBILITY_MODE` decides

**AC-1.7 (S) No token**
**Given** no Authorization header
**When** any `/api/v1/` endpoint except `/auth/login` is called
**Then** the API returns 401

---

## US-2 Status summary tiles

### Happy Path

**AC-2.1 (P) Tile counts for Procurement**
**Given** Meera is signed in
**When** the workspace loads
**Then** the tiles show Due soon **3**, Awaiting me **2**, At risk **1**

**AC-2.2 (P) Tile counts differ by user**
**Given** Daniel is signed in
**When** the workspace loads
**Then** the tiles show Due soon **3**, Awaiting me **2**, At risk **1** (under SCOPED: 1 / 2 / 1)

**AC-2.3 (P) Tile filters the list**
**Given** Meera is on the workspace
**When** she clicks the At risk tile
**Then** only C2 (Orbit Logistics) is listed and the tile shows as active

**AC-2.4 (P) Clearing the filter**
**Given** the At risk filter is active
**When** Meera clicks the At risk tile again
**Then** the filter is removed and all 6 contracts are listed

### Edge Cases

Each of AC-2.5 to AC-2.8 is a test fixture contract that is **not** expired.

**AC-2.5 (E) 30-day boundary**
**Given** a contract whose notice deadline is today + 30 days
**When** the summary is calculated
**Then** it counts in At risk and **not** in Due soon

**AC-2.6 (E) 31-day and 90-day boundaries**
**Given** contracts whose notice deadlines are today + 31 and today + 90
**When** the summary is calculated
**Then** both count in Due soon

**AC-2.7 (E) Outside the window**
**Given** a contract whose notice deadline is today + 91
**When** the summary is calculated
**Then** it is in no bucket

**AC-2.8 (E) Notice deadline already passed**
**Given** a contract whose notice deadline was 5 days ago and whose expiry date is in the future
**When** the summary is calculated
**Then** it counts in At risk, and the detail shows "Notice deadline passed 5 days ago" in red

**AC-2.9 (E) Expired contract**
**Given** C6 (expiry 15 Nov 2026)
**When** the summary is calculated
**Then** C6 is in no bucket and shows an "Expired" badge

**AC-2.10 (E) Completed approvals do not count**
**Given** Sofia's approval on C5 has status DONE
**When** Sofia's summary is calculated
**Then** C5 is not counted in Awaiting me

**AC-2.11 (E) Overlapping tiles**
**Given** C2 is At risk and Meera's approval on C2 is PENDING
**When** Meera's summary is calculated
**Then** C2 counts in both At risk and Awaiting me

**AC-2.12 (E) Zero state**
**Given** Nina Patel (no approvals assigned) is signed in
**When** the workspace loads
**Then** the tiles show Due soon 3, Awaiting me 0, At risk 1, and clicking Awaiting me shows "No contracts in this group"

### Error States

**AC-2.13 (E) Summary service fails**
**Given** the summary API returns a 5xx error
**When** the workspace loads
**Then** the tiles show "–" with "Counts unavailable – Retry", and the list still loads

### Non-Functional Criteria

**AC-2.14 (NF) Counts agree with the list**
**Given** any user and any bucket
**When** the tile count is compared with the number of rows returned by `GET /contracts?bucket=<bucket>`
**Then** the two numbers are equal

**AC-2.15 (NF) Summary speed**
**Given** 1,000 contracts in the database
**When** the summary is requested
**Then** it responds in under 500 ms (p95, local environment)

---

## US-3 Contract list

### Happy Path

**AC-3.1 (P) Row content and order**
**Given** Meera is on the workspace
**When** the list loads
**Then** each row shows the title, supplier, notice deadline and bucket badge, sorted by nearest notice deadline: **C2** (17 Dec 2026), **C4** (5 Jan 2027), **C1** (30 Jan 2027), **C3** (20 Feb 2027), **C5** (2 Jul 2027), then the expired **C6** last.

**AC-3.2 (P) Default selection**
**Given** the list has loaded
**When** no contract is selected yet
**Then** the first row is selected and its detail is shown

### Edge Cases

**AC-3.3 (E) Paging**
**Given** 60 visible contracts
**When** the list loads
**Then** 25 rows are shown and "Load more" fetches the next 25

**AC-3.4 (E) Empty list**
**Given** no contracts are registered yet
**When** the list loads
**Then** it shows "No contracts registered yet" and the detail panel is empty

### Error States

**AC-3.5 (E) List service fails**
**Given** the list API fails
**When** the workspace loads
**Then** the list shows "Contracts could not be loaded – Retry"

---

## US-4 Search

### Happy Path

**AC-4.1 (P) Search by supplier**
**Given** Meera is on the workspace
**When** she types "apex"
**Then** only C1 is listed

**AC-4.2 (P) Search by reference**
**Given** Meera is on the workspace
**When** she types "NS-2026-0004"
**Then** only C4 is listed

**AC-4.3 (P) Search by title, case-insensitive and partial**
**Given** Meera is on the workspace
**When** she types "LICENCE"
**Then** C3 "Vertex Software – Licence Renewal" is listed

**AC-4.4 (P) Search combined with a tile**
**Given** the Due soon tile is active
**When** Meera types "north"
**Then** only C4 Northwind Cloud is listed (Due soon AND matches "north"), and clearing the tile while keeping "north" still lists only C4

### Edge Cases

**AC-4.5 (N) Term too short**
**Given** the search box is empty
**When** the user types one character
**Then** no search runs, and the hint "Type at least 2 characters" is shown

**AC-4.6 (N) No match**
**Given** Meera is on the workspace
**When** she types "zzzz"
**Then** the list shows "No contracts match 'zzzz'" with a "Clear search" action that restores the full list

**AC-4.7 (E) Special characters**
**Given** Meera is on the workspace
**When** she types `%_'";--`
**Then** no error occurs, the characters are treated as literal text, and the result is "No contracts match"

### Permission

**AC-4.8 (S) [SCOPED] Search respects visibility** *(under ALL, Daniel finds C5)*
**Given** Daniel is signed in
**When** he searches "meridian" (C5, which he cannot see)
**Then** no results are returned

---

## US-5 Contract detail

### Happy Path

**AC-5.1 (P) Full detail**
**Given** Meera selects C1 Apex IT Services
**When** the detail loads
**Then** it shows:

- **Owner:** Kavya Rao, IT Operations
- **Expiry:** 31 Mar 2027
- **Notice deadline:** 30 Jan 2027 · 63 days
- **Status:** In review
- **Next:** Finance pricing confirmation · Sofia Marques · due 15 Dec 2026
- **Approvals:** Procurement · done, Legal · in review, Finance · pending
- **Version:** "v3 · Approved version"

**AC-5.2 (P) Activity feed**
**Given** C1 is selected
**When** the activity loads
**Then** up to 10 events are shown, newest first, each with the action, the actor and the date

### Edge Cases

**AC-5.3 (E) Notice deadline passed**
**Given** a contract whose notice deadline has passed but which has not expired
**When** it is selected
**Then** the notice deadline shows in red as "passed N days ago"

**AC-5.4 (E) No next action**
**Given** a contract without a next action
**When** it is selected
**Then** it shows "Next action: not set" in amber

**AC-5.5 (E) No approvers**
**Given** C6 has no approvers
**When** it is selected
**Then** the Approvals section shows "No approvers assigned"

**AC-5.6 (E) No approved version**
**Given** a contract whose versions are all DRAFT
**When** it is selected
**Then** the version label shows "v1 · Draft – not approved" with a warning icon

**AC-5.7 (P) Review button greyed out**
**Given** MVP1
**When** any contract is selected
**Then**:

- the Review contract button is shown disabled, with the tooltip "Coming in MVP2"
- clicking it does nothing and sends no request
- it is announced as disabled to screen readers

---

## US-6 View source

### Happy Path

**AC-6.1 (P) Approved version opens by default**
**Given** C1 has v1 SUPERSEDED, v2 SUPERSEDED and v3 APPROVED
**When** the user clicks View source
**Then** v3 opens read-only in the viewer, labelled "v3 · Approved version"

**AC-6.2 (P) Earlier version**
**Given** the viewer is open
**When** the user selects v1
**Then** v1 opens with the banner "Superseded – not the current version"

**AC-6.3 (P) Document views are audited**
**Given** Meera views C1 v3
**When** the activity is reloaded
**Then** the event "Document viewed · v3 · Meera Iyer" is recorded

### Edge Cases

**AC-6.4 (E) No document**
**Given** a contract with no versions
**When** it is selected
**Then** View source is disabled with the tooltip "No document uploaded"

**AC-6.5 (E) DOCX version**
**Given** the current version is a DOCX file
**When** the user clicks View source
**Then** the DOCX renders inline in the viewer (`mammoth` + HTML sanitization), can also be downloaded with its original name, and the view is audited

**AC-6.6 (E) File missing from storage**
**Given** a version row exists but its file is missing
**When** the user opens it
**Then** the message "Document unavailable – contact Procurement" is shown, the API returns 404 `FILE_NOT_FOUND`, and an error is logged

### Permission

**AC-6.7 (S) [SCOPED] No file access without visibility**
**Given** Daniel is signed in
**When** he calls `GET /contracts/{C5}/versions/{v}/file`
**Then** the API returns 404 and no bytes are streamed

---

## US-7 Supplier Management API

### Happy Path

**AC-7.1 (P) Create a supplier**
**Given** a PROCUREMENT token
**When** `POST /api/v1/suppliers` is called with `{name:"Apex IT Services", country:"LU", category:"IT Services"}`
**Then** the API returns 201 with `supplier_code` "SUP-nnnn" and status ACTIVE, and an audit event is written

**AC-7.2 (P) List and search**
**Given** suppliers exist
**When** `GET /api/v1/suppliers?q=apex` is called
**Then** matching suppliers are returned, paged

**AC-7.3 (P) Deactivate**
**Given** an ACTIVE supplier
**When** `PATCH /api/v1/suppliers/{id}` is called with `{status:"INACTIVE"}`
**Then** the API returns 200 with status INACTIVE, and existing contracts keep their link

### Negative

**AC-7.4 (N) Missing fields**
**Given** a body without `name`
**When** POST is called
**Then** the API returns 422 `VALIDATION_ERROR` with a field-level detail

**AC-7.5 (N) Duplicate name and country**
**Given** "Apex IT Services" in LU already exists
**When** it is created again in any letter case
**Then** the API returns 409 `SUPPLIER_DUPLICATE`

**AC-7.6 (N) Duplicate ERP reference**
**Given** an ERP reference that already exists
**When** a supplier is created with it
**Then** the API returns 409 `ERP_REFERENCE_DUPLICATE`

**AC-7.7 (N) Invalid email or blank/invalid country**
**Given** `contact_email` `"abc"`, blank/`null` `country`, or non-ISO `country` (`"Luxembourg"`, `"XX"`, `"ZZ"`)
**When** POST or PATCH is called
**Then** the API returns `422 VALIDATION_ERROR`: blank/`null` `country` returns `"Country is mandatory."` and any non-ISO 3166-1 alpha-2 value returns `"Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US)."`

### Permission

**AC-7.8 (S) Writes reserved to Procurement and Admin**
**Given** a LEGAL, FINANCE, SECURITY or BUSINESS_OWNER token
**When** POST or PATCH is called
**Then** the API returns 403 `FORBIDDEN`, and GET still works

**AC-7.9 (E) Unknown supplier**
**Given** an ID that does not exist
**When** `GET /suppliers/{id}` is called
**Then** the API returns 404 `SUPPLIER_NOT_FOUND`

---

## US-8 Contract Creation API

### Happy Path

**AC-8.1 (P) Create a contract**
**Given** a PROCUREMENT token, an active supplier and an existing owner
**When** POST /contracts is called with start 1 Apr 2024, expiry 31 Mar 2027 and notice_period_days 60
**Then** the API returns 201 with `contract_ref` "NS-2026-nnnn", `notice_deadline` "2027-01-30" and status DRAFT, an audit event is written, and the contract appears in the workspace

**AC-8.2 (P) Updating dates recalculates the deadline**
**Given** C1
**When** PATCH sets notice_period_days to 120
**Then** `notice_deadline` becomes 2026-12-01 (3 days away), C1 moves from Due soon to **At risk**, and the change appears in the activity

### Negative

**AC-8.3 (N) Date range**
**Given** expiry_date ≤ start_date
**When** POST is called
**Then** the API returns 422 `INVALID_DATE_RANGE`

**AC-8.4 (N) Notice deadline before start**
**Given** start 1 Nov 2026, expiry 30 Nov 2026 and notice_period_days 60
**When** POST is called
**Then** the API returns 422 `NOTICE_BEFORE_START`

**AC-8.5 (N) Inactive or unknown supplier**
**Given** supplier_id is INACTIVE or does not exist
**When** POST is called
**Then** the API returns 422 `SUPPLIER_INACTIVE` or `SUPPLIER_NOT_FOUND`

**AC-8.6 (N) Read-only notice deadline**
**Given** the body contains `notice_deadline`
**When** POST or PATCH is called
**Then** the API returns 422 `READ_ONLY_FIELD`

**AC-8.7 (N) Negative notice period and invalid currency**
**Given** notice_period_days = -1, or currency "EURO"
**When** POST is called
**Then** the API returns 422

### Permission

**AC-8.8 (S) Writes reserved to Procurement and Admin**
**Given** a FINANCE token
**When** POST /contracts is called
**Then** the API returns 403

---

## US-9 Version upload API

### Happy Path

**AC-9.1 (P) Upload a new version**
**Given** C1 has v1 and v2
**When** a PDF is uploaded with version_status DRAFT
**Then** the API returns 201 with version_no 3 and a sha256 checksum, and v1 and v2 are unchanged

**AC-9.2 (P) Approved version via review decision supersedes prior approved version**
**Given** v3 is `APPROVED` and a new `DRAFT` (v5) is uploaded (resetting prior `DONE`/`RETURNED` reviews to `PENDING`)
**When** all assigned approvers submit `DONE` via `POST /contracts/{id}/approvers/decision`
**Then** v3 becomes `SUPERSEDED`, v5 becomes `APPROVED`, and direct upload with `version_status=APPROVED` is rejected (`422 VERSION_APPROVAL_REQUIRES_REVIEW`)

### Negative

**AC-9.3 (N) Unsupported type**
**Given** a `.exe`, `.png`, or a PDF renamed from `.exe` (MIME sniffed)
**When** it is uploaded
**Then** the API returns 415 `UNSUPPORTED_FILE_TYPE` and no version is created

**AC-9.4 (N) File too large**
**Given** a 21 MB PDF
**When** it is uploaded
**Then** the API returns 413 `FILE_TOO_LARGE`

**AC-9.5 (N) Empty file**
**Given** a 0-byte file
**When** it is uploaded
**Then** the API returns 422 `EMPTY_FILE`

### Exception

**AC-9.6 (E) Storage write fails**
**Given** the storage write fails
**When** a file is uploaded
**Then** the API returns 503 `STORAGE_UNAVAILABLE`, no version row exists (transaction rolled back), and the version number is not consumed

**AC-9.7 (E) Concurrent uploads**
**Given** two uploads to the same contract at the same moment
**When** both complete
**Then** they receive distinct, consecutive version numbers

### Permission

**AC-9.8 (S) Writes reserved to Procurement and Admin**
**Given** a LEGAL token
**When** a version is uploaded
**Then** the API returns 403

---

## US-10 Approver assignment API

### Happy Path

**AC-10.1 (P) Assign approvers**
**Given** C4 and the users Meera, Sofia and Lucas
**When** `PUT /contracts/{C4}/approvers` is called with Procurement Meera IN_REVIEW, Finance Sofia PENDING and Security Lucas PENDING
**Then** the API returns 200, Lucas's Awaiting me count goes up by 1, C4 becomes visible to Lucas, and an audit event is written

**AC-10.2 (P) Diff-update the list without losing history (Q61)**
**Given** C4 has assigned approvers (including prior `DONE`/`RETURNED` decisions)
**When** `PUT /contracts/{C4}/approvers` removes undecided approvers, adds, or reorders approvers
**Then** removed users lose visibility unless another rule (BR-7) applies, retained approvers preserve their existing `ContractApproval` IDs and `DONE`/`RETURNED` decisions, removing an approver who has already decided (`DONE`/`RETURNED`) returns `409 DECIDED_APPROVER_LOCKED`, `SIGNED`/`ACTIVE`/`TERMINATED` contracts return `422 APPROVALS_LOCKED`, and `APPROVERS_ASSIGNED` records full `previous`/`current`/`added`/`removed`/`updated` snapshots

**AC-10.7 (P/S) Review decisions, signed copy, and status preconditions (Q49, Q61, Q65)**
**Given** a contract with assigned approvers and uploaded documents
**When** assigned approvers call `POST /contracts/{id}/approvers/decision`, a signed copy (`is_signed=true`) is uploaded, or `PATCH /contracts/{id}` targets `SIGNED`/`ACTIVE`
**Then** unassigned users receive `403 FORBIDDEN` (audited as `PERMISSION_DENIED`), `APPROVAL_DECIDED` records `previous_status` and `version_no`, signed copies require completed reviews + an `APPROVED` version (`422 SIGNED_COPY_REQUIRES_APPROVAL`), and `SIGNED`/`ACTIVE` require completed reviews, an `APPROVED` version, a signed copy, and `effective_date` (`<= today` for `ACTIVE`)

### Negative

**AC-10.3 (N) No self-approval**
**Given** Kavya owns C1
**When** PUT includes Kavya as an approver
**Then** the API returns 422 `SELF_APPROVAL_NOT_ALLOWED` and nothing changes

**AC-10.4 (N) Duplicate approver**
**Given** the same user appears twice in the list
**When** PUT is called
**Then** the API returns 422 `DUPLICATE_APPROVER`

**AC-10.5 (N) Unknown user, invalid status, or decision status on assignment**
**Given** a user ID that does not exist, status "APPROVED", or decision status "DONE" / "RETURNED" (approving on another user's behalf)
**When** PUT is called
**Then** the API returns 422

### Permission

**AC-10.6 (S) Writes reserved to Procurement and Admin**
**Given** a BUSINESS_OWNER token
**When** PUT is called
**Then** the API returns 403

---

## US-11 Admin User Management & Email Validation

### Happy Path

**AC-11.1 (P) Search, filter, and list users**
**Given** an `ADMIN` user on the `Users` tab or calling `GET /api/v1/admin/users`
**When** they search `q` (name, email, department) and filter by `role` or `active`
**Then** matching users are returned paged, active-first, without `password_hash`

**AC-11.2 (P) Create user and login**
**Given** an `ADMIN` submitting a valid user (normalized lowercase email, `password` ≥ 8 chars)
**When** `POST /api/v1/admin/users` succeeds
**Then** 201 is returned, a `USER_CREATED` audit event is recorded, and active users can sign in via `POST /api/v1/auth/login`

**AC-11.3 (P) Edit user, reset password, and deactivate**
**Given** an existing non-self user
**When** the `ADMIN` edits profile/role/department, resets the password, or toggles `active`
**Then** `PATCH /api/v1/admin/users/{id}` returns 200, writes `USER_UPDATED` (without plaintext password), and deactivating invalidates existing JWTs immediately (`401`)

### Negative

**AC-11.4 (N) Case-insensitive duplicate email**
**Given** a user email already exists in any letter case (`uq_users_lower_email`)
**When** `POST` or `PATCH /api/v1/admin/users` uses that email
**Then** the API returns 409 `USER_EMAIL_DUPLICATE`

**AC-11.5 (N) Invalid email format across Login, Supplier, and User forms/APIs**
**Given** an invalid email (e.g. missing `@`, missing domain dot like `user@nodot`, spaces, or >254 chars)
**When** submitted in the UI (Login, QuickSupplierModal, UserModal) or sent to `/auth/login`, `/suppliers`, or `/admin/users`
**Then** the UI blocks submission with an accessible inline field error (`aria-invalid="true"`), and the API returns 422 `VALIDATION_ERROR` with a clean field-level message

### Permission & Guardrails

**AC-11.6 (S) ADMIN-only access and self-lockout protection**
**Given** a non-`ADMIN` role (`PROCUREMENT`, `LEGAL`, `FINANCE`, `SECURITY`, `BUSINESS_OWNER`)
**When** viewing the sidebar or calling `/api/v1/admin/users*`
**Then** the `Users` tab is hidden and the API returns 403 `FORBIDDEN`; an `ADMIN` attempting to deactivate themselves or demote their own role receives 409 `SELF_DEACTIVATION_FORBIDDEN` / `SELF_ROLE_CHANGE_FORBIDDEN`

---

## Cross-cutting Non-Functional Criteria

**AC-X.1 (NF) Error format**
**Given** any 4xx or 5xx response
**Then** the body is `{ "error": { "code", "message", "details": [] } }` and contains no stack trace

**AC-X.2 (NF) Audit is append-only**
**Given** the audit_events table
**When** UPDATE or DELETE is attempted by the application role
**Then** it is refused (DB permission or trigger)

**AC-X.3 (NF) Accessibility**
**Given** the workspace
**Then**:

- tiles, list rows, search and View source are reachable and operable by keyboard
- bucket badges carry text, not colour alone
- contrast meets WCAG 2.1 AA

**AC-X.4 (NF) Workspace load**
**Given** the seed data in the local environment
**When** the workspace loads
**Then** the first contentful view (tiles + list) appears in under 2 s

---

## Coverage Matrix

| Story | P | N | E | S | NF |
|---|---|---|---|---|---|
| US-1 Sign-in & visibility | 1.1, 1.8 | 1.4 | 1.5 | 1.2, 1.3, 1.6, 1.7, 1.9 | – |
| US-2 Tiles | 2.1–2.4 | – | 2.5–2.13 | 1.2 (scope) | 2.14, 2.15 |
| US-3 List | 3.1, 3.2 | – | 3.3–3.5 | via 1.2 | X.4 |
| US-4 Search | 4.1–4.4 | 4.5, 4.6 | 4.7 | 4.8 | – |
| US-5 Detail | 5.1, 5.2, 5.7 | – | 5.3–5.6 | 1.6 | X.3 |
| US-6 View source | 6.1–6.3 | – | 6.4–6.6 | 6.7 | – |
| US-7 Supplier API | 7.1–7.3 | 7.4–7.7 | 7.9 | 7.8 | X.1 |
| US-8 Contract API | 8.1, 8.2 | 8.3–8.7 | – | 8.8 | X.1, X.2 |
| US-9 Version API | 9.1, 9.2 | 9.3–9.5 | 9.6, 9.7 | 9.8 | – |
| US-10 Approver API | 10.1, 10.2 | 10.3–10.5 | – | 10.6 | – |
| US-11 Admin Users & Email | 11.1–11.3 | 11.4, 11.5 | – | 11.6 | X.1, X.2 |

## Notes

- Expected values assume today = 28 Nov 2026. In automated tests, freeze the clock (e.g. `freezegun`) so the results stay stable.
- AC-2.5 to AC-2.8 use separate boundary fixtures, not the 6 seed contracts.
- Decided 28 Nov 2026: separate buckets; everyone sees everything (ALL); Review greyed out.
- Run [SCOPED] scenarios with VISIBILITY_MODE=SCOPED so the scoped rule stays tested.
