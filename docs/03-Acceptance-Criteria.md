---
artifact: acceptance-criteria
version: "2.0"
created: 2026-11-28
updated: 2026-11-29 (v2.1: contract category and source location; CC-02: D5 baseline verified against the backend tests)
status: draft – rewrite for review
supersedes: "1.1 (in git history)"
---

# Acceptance Criteria: Northstar Contract Workspace – MVP1

## Story Context

These criteria define "done" for the MVP1 stories in `02-User-Stories.md` plus US-12 (CC-03):

| Story | Slice |
|---|---|
| US-1 | Sign in and visibility |
| US-2 | Status tiles (Due soon / Awaiting me / At risk) |
| US-3 | Contract list |
| US-4 | Search |
| US-5 | Contract detail panel |
| US-6 | View source (document viewer and version history) |
| US-7 | Supplier management (UI + API) |
| US-8 | Contract creation (wizard step 1 + API) |
| US-9 | Document versions (wizard step 2 + API) |
| US-10 | Approver assignment and approval controls (wizard step 3 + API) |
| US-11 | Admin user management and email validation |
| US-12 | In-app notifications, 90/60/30 reminders, Monday escalation and simulated email log (CC-03) |
| US-13 | Renewal workflow and version-bound review UI (CC-04 — superseded by US-16) |
| US-16 | Unified ReviewCycle workflow (CC-06: Initial approval, Amendment, Renewal) |

**Scope boundary.** CC-06 (**US-16**) unifies contract approvals (`US-10`) and renewals (`US-13`) into one `ReviewCycle` model across `INITIAL_APPROVAL`, `AMENDMENT`, and `RENEWAL`. RAG and MCP remain out of scope for this document (CC-05). Notifications and renewal alerts were added by CC-03 (US-12) and extended in CC-06.

**This file is the only source of acceptance criteria.** The headline criteria in `02-User-Stories.md` are summaries and must link here rather than define their own IDs.

### How to read each criterion

- **One criterion = one observable outcome.** If a "Then" fails, the criterion name tells you exactly what broke.
- **Layer tag.** `[UI]` is verified in the browser (or Vitest + Testing Library). `[API]` is verified with pytest or Postman against `/api/v1`. A behaviour that matters on both layers has two criteria.
- **Type tag.** `P` positive · `N` negative (invalid input) · `E` edge case or system failure · `S` security / permission · `NF` non-functional.
- **[SCOPED]** criteria run with `VISIBILITY_MODE=SCOPED` (the current default). Criteria that test open visibility explicitly state `VISIBILITY_MODE=ALL`.
- **Write calls.** Every PATCH, PUT, version upload and approval decision in these criteria sends `If-Match` with the entity's current version unless the criterion says otherwise (see US-X concurrency criteria).

### Test baseline

- **Today = 28 Nov 2026**, business time zone Europe/Luxembourg. Automated tests freeze the clock.
- Fresh database loaded by `seed.py`. All seed users share the password set in `SEED_USER_PASSWORD`.

**Seed users**

| Key | Name | Role | Department |
|---|---|---|---|
| U1 | Meera Iyer | PROCUREMENT | Procurement |
| U2 | Daniel Weber | LEGAL | Legal |
| U3 | Sofia Marques | FINANCE | Finance |
| U4 | Lucas Klein | SECURITY | IT Security |
| U5 | Kavya Rao | BUSINESS_OWNER | IT Operations |
| U6 | Tom Becker | BUSINESS_OWNER | Facilities |
| U7 | Admin | ADMIN | IT |
| U8 | Nina Patel | LEGAL | Legal |

**Seed contracts** (notice deadline = expiry − notice period; days counted from 28 Nov 2026)

| Key | Ref | Title | Owner | Status | Expiry | Notice | Notice deadline | Days | Bucket | Approvals | Versions |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 | NS-2026-0001 | Apex IT Services – Support Renewal | Kavya | IN_REVIEW | 31 Mar 2027 | 60 | 30 Jan 2027 | 63 | Due soon | Meera DONE, Daniel IN_REVIEW, Sofia PENDING | v1 SUPERSEDED, v2 SUPERSEDED, v3 APPROVED |
| C2 | NS-2026-0002 | Orbit Logistics – Courier SLA | Tom | IN_REVIEW | 31 Jan 2027 | 45 | 17 Dec 2026 | 19 | At risk | Meera PENDING, Daniel PENDING | v1 APPROVED, v2 DRAFT |
| C3 | NS-2026-0003 | Vertex Software – Licence Renewal | Kavya | IN_REVIEW | 21 May 2027 | 90 | 20 Feb 2027 | 84 | Due soon | Meera PENDING, Lucas PENDING | v1 DRAFT (DOCX) |
| C4 | NS-2026-0004 | Northwind Cloud – Hosting Services | Kavya | IN_REVIEW | 4 Feb 2027 | 30 | 5 Jan 2027 | 38 | Due soon | Meera DONE, Sofia PENDING | v1 APPROVED |
| C5 | NS-2026-0005 | Meridian Facilities – Cleaning Services | Tom | ACTIVE | 30 Sep 2027 | 90 | 2 Jul 2027 | 216 | none | Meera DONE, Sofia DONE | v1 APPROVED, signed |
| C6 | NS-2026-0006 | Helix Print – Office Printing | Tom | ACTIVE | 15 Nov 2026 | 30 | 16 Oct 2026 | expired | none (Expired) | none | none |
| C7 | NS-2026-0007 | Lexis Partners – Legal Advisory Retainer (confidential) | Kavya | IN_REVIEW | 30 Nov 2027 | 90 | 1 Sep 2027 | 277 | none | Nina PENDING | v1 DRAFT |

**Expected tiles under ALL** (asserted in `backend/tests/test_workspace_and_search.py::test_workspace_summary_counts_under_all` and `test_auth_and_visibility.py::test_visibility_mode_all_shows_all_contracts`) – every user sees the 6 non-confidential contracts (C1–C6), and Kavya, Nina, and Admin also see confidential C7 (7 total). Due soon **3** (C1, C3, C4), At risk **1** (C2). Awaiting me is personal:

| User | Awaiting me |
|---|---|
| Meera | 2 (C2, C3) |
| Daniel | 2 (C1, C2) |
| Sofia | 2 (C1, C4) |
| Lucas | 1 (C3) |
| Nina | 1 (C7) |
| Kavya, Tom, Admin | 0 |

**Expected tiles under [SCOPED] – the default** (asserted in `backend/tests/test_auth_and_visibility.py::test_visibility_mode_scoped_counts_and_404`)

| User | Visible contracts | Due soon | Awaiting me | At risk |
|---|---|---|---|---|
| Meera (Procurement) | 6 (C1–C6; C7 hidden as confidential) | 3 | 2 | 1 |
| Daniel (Legal) | C1, C2 | 1 | 2 | 1 |
| Sofia (Finance) | C1, C4, C5 | 2 | 2 | 0 |
| Lucas (Security) | C3 | 1 | 1 | 0 |
| Kavya (Owner) | C1, C3, C4, C7 | 3 | 0 | 0 |
| Tom (Owner) | C2, C5, C6 | 0 | 0 | 1 |
| Nina (Legal) | C7 | 0 | 1 | 0 |
| Admin (Admin) | 7 (C1–C7, all) | 3 | 0 | 1 |

---

## US-1 Sign in and visibility

### Happy Path

#### AC-1.1 [UI] (P) Successful sign-in shows the user's identity

**Given** Meera is on the sign-in screen

**When** she enters `meera.iyer@northstar.test` and the seed password and submits

**Then** the workspace opens and the header shows "Meera Iyer" and the role "Procurement"

#### AC-1.2 [API] (P) Sign-in issues a 15-minute token

**Given** Meera's valid credentials

**When** `POST /api/v1/auth/login` is called

**Then** the API returns 200 with a bearer token whose `expires_in` is 900 seconds

#### AC-1.3 [API] (P) Sign-in is audited

**Given** Meera signs in successfully

**When** the audit events for her user are read

**Then** one new `LOGIN` event exists with her user ID as actor

#### AC-1.4 [API] (P) Open visibility (`ALL`): users read all non-confidential contracts plus assigned confidential

**Given** `VISIBILITY_MODE=ALL` and Nina (approver on confidential C7, owns nothing) is signed in

**When** she calls `GET /api/v1/contracts`

**Then** the response contains all 7 seed contracts (C1–C6 plus C7) and `total` = 7 (while an unassigned user such as Daniel sees the 6 non-confidential contracts)

#### AC-1.5 [API] (S) [SCOPED] Approver sees only their contracts

**Given** `VISIBILITY_MODE=SCOPED` and Daniel (approver on C1 and C2 only) is signed in

**When** he calls `GET /api/v1/contracts`

**Then** the response contains exactly C1 and C2 and `total` = 2

#### AC-1.6 [API] (S) [SCOPED] Procurement sees all non-confidential contracts

**Given** `VISIBILITY_MODE=SCOPED` and Meera is signed in

**When** she calls `GET /api/v1/contracts`

**Then** the response contains all 6 non-confidential seed contracts (C1–C6), excluding confidential C7 because she is unassigned

### Error States

#### AC-1.7 [UI] (N) Wrong password

**Given** Meera is on the sign-in screen

**When** she submits her email with a wrong password

**Then** the message "Email or password is incorrect." is shown, she stays on the sign-in screen, and no token is stored in the browser

#### AC-1.8 [API] (N) Unknown email gets the same response as a wrong password

**Given** an email that does not exist, and separately a real email with a wrong password

**When** `POST /api/v1/auth/login` is called with each

**Then** both return 401 `UNAUTHORIZED` with the identical message "Email or password is incorrect."

#### AC-1.9 [API] (E) Expired token is rejected

**Given** a token issued more than 15 minutes ago

**When** `GET /api/v1/contracts` is called with it

**Then** the API returns 401 `UNAUTHORIZED` with the message "Your session has expired – please sign in again."

#### AC-1.10 [UI] (E) Expired session returns the user to sign-in

**Given** Meera's token has expired while the workspace is open

**When** she clicks any contract

**Then** she is returned to the sign-in screen with the notice "Your session has expired – please sign in again"

#### AC-1.11 [API] (E) Deactivated user's token stops working

**Given** Meera holds a valid token and an Admin then deactivates her account

**When** she calls `GET /api/v1/contracts` with the same token

**Then** the API returns 401 `UNAUTHORIZED`

### Non-Functional: Security

#### AC-1.12 [API] (S) No token, no data

**Given** no `Authorization` header

**When** any `/api/v1/` endpoint other than `/auth/login` is called

**Then** the API returns 401 `UNAUTHORIZED` and no business data in the body

#### AC-1.13 [API] (S) [SCOPED] Invisible contract looks like a missing one

**Given** `VISIBILITY_MODE=SCOPED` and Daniel is signed in

**When** he calls `GET /api/v1/contracts/{C5 id}` and, separately, `GET /api/v1/contracts/{random UUID}`

**Then** both return 404 `CONTRACT_NOT_FOUND` with identical bodies

#### AC-1.14 [API] (S) [SCOPED] Denied access is audited

**Given** the call in AC-1.13 for C5

**When** the audit events are read

**Then** one `PERMISSION_DENIED` event exists with Daniel as actor and C5 as the entity

#### AC-1.15 [API] (S) Visibility cannot be changed by the client

**Given** `VISIBILITY_MODE=SCOPED` and Daniel is signed in

**When** he calls `GET /api/v1/contracts?visibility=ALL` with an extra header `X-Visibility: ALL`

**Then** the response still contains exactly C1 and C2

#### AC-1.16 [API] (S) Confidential contracts are hidden from unassigned users in both visibility modes

**Given** a confidential contract (such as C7, owned by Kavya with Nina as assigned approver) and Meera (Procurement, unassigned) in either `VISIBILITY_MODE=ALL` or `VISIBILITY_MODE=SCOPED`

**When** Meera lists or searches contracts, or calls `GET`, `PATCH`, `PUT /approvers`, `POST /versions`, or `GET /versions/{id}/file` on C7

**Then** C7 is omitted from list/search results, and each direct endpoint returns 404 `CONTRACT_NOT_FOUND` with a `PERMISSION_DENIED` audit event

#### AC-1.17 [API] (S) Confidential contract is visible to Admin, owner, creator, and assigned approvers

**Given** a confidential contract

**When** the Admin, the contract owner, the creator, or an assigned approver lists, searches, or opens the contract or its document versions

**Then** the contract is returned with `confidential: true`

#### AC-1.18 [API] (S) Toggling confidential flag is audited and immediately enforced

**Given** Admin updates a contract's `confidential` flag via `PATCH /api/v1/contracts/{id}`

**When** the update succeeds

**Then** a `CONTRACT_UPDATED` audit event records `"confidential"` in `changed_fields` with the new boolean value, and unassigned users immediately lose (or regain) visibility

---

## US-2 Status summary tiles

### Happy Path

#### AC-2.1 [UI] (P) Tile counts for Procurement

**Given** Meera is signed in

**When** the workspace loads

**Then** the tiles show Due soon **3**, Awaiting me **2**, At risk **1**

#### AC-2.2 [API] (P) Awaiting me is personal

**Given** Daniel, Sofia, Lucas and Kavya each sign in

**When** each calls `GET /api/v1/workspace/summary`

**Then** `awaiting_me` is 2, 2, 1 and 0 respectively, and `due_soon` = 3 and `at_risk` = 1 for all four

#### AC-2.3 [UI] (P) Clicking a tile filters the list

**Given** Meera is on the workspace with no filter

**When** she clicks the At risk tile

**Then** the list shows exactly 1 row (C2 Orbit Logistics) and the At risk tile is shown as selected

#### AC-2.4 [UI] (P) Clicking the active tile again clears the filter

**Given** the At risk tile is selected

**When** Meera clicks it again

**Then** no tile is selected and the list shows all 6 contracts

#### AC-2.5 [UI] (P) Only one tile is active at a time

**Given** the At risk tile is selected

**When** Meera clicks Due soon

**Then** only Due soon is selected and the list shows exactly C4, C1, C3 in that order

### Edge Cases

AC-2.6 to AC-2.10 use dedicated test fixtures (status IN_REVIEW, not expired), not the seed contracts.

#### AC-2.6 [API] (E) Notice deadline in 30 days is At risk

**Given** a contract whose notice deadline is 28 Dec 2026 (today + 30)

**When** the summary is calculated

**Then** it counts in At risk and not in Due soon

#### AC-2.7 [API] (E) Notice deadline in 31 days is Due soon

**Given** a contract whose notice deadline is 29 Dec 2026 (today + 31)

**When** the summary is calculated

**Then** it counts in Due soon and not in At risk

#### AC-2.8 [API] (E) Notice deadline in 90 days is Due soon

**Given** a contract whose notice deadline is 26 Feb 2027 (today + 90)

**When** the summary is calculated

**Then** it counts in Due soon

#### AC-2.9 [API] (E) Notice deadline in 91 days is in no bucket

**Given** a contract whose notice deadline is 27 Feb 2027 (today + 91)

**When** the summary is calculated

**Then** it counts in neither Due soon nor At risk

#### AC-2.10 [API] (E) Passed notice deadline on a live contract is At risk

**Given** a contract whose notice deadline was 23 Nov 2026 (5 days ago) and whose expiry is 31 Dec 2026

**When** the summary is calculated

**Then** it counts in At risk

#### AC-2.11 [API] (E) Expired contract is in no bucket

**Given** C6 (expired 15 Nov 2026)

**When** the summary is calculated

**Then** C6 counts in neither Due soon nor At risk

#### AC-2.12 [API] (E) Completed approvals are not "awaiting"

**Given** Sofia's approval on C5 is DONE and on C1 is PENDING

**When** Sofia's summary is calculated

**Then** `awaiting_me` counts C1 and not C5

#### AC-2.13 [API] (E) A contract can be At risk and Awaiting me at once

**Given** C2 is At risk and Meera's approval on C2 is PENDING

**When** Meera's summary is calculated

**Then** C2 is counted in both `at_risk` and `awaiting_me`

#### AC-2.14 [UI] (E) Empty tile shows an empty-group message

**Given** Kavya (no approvals) is signed in

**When** she clicks Awaiting me

**Then** the tile shows 0 and the list shows "No contracts in this group"

### Error States

#### AC-2.15 [UI] (E) Summary failure does not block the list

**Given** `GET /workspace/summary` returns 500

**When** the workspace loads

**Then** the tiles show "–" with "Counts unavailable – Retry", and the contract list still shows 6 rows

#### AC-2.16 [UI] (E) Retry recovers the tiles

**Given** the tiles show "Counts unavailable – Retry" and the summary API has recovered

**When** the user clicks Retry

**Then** the tiles show 3 / 2 / 1 for Meera

### Non-Functional

#### AC-2.17 [API] (NF) Tile counts always match the filtered list

**Given** any seed user and any bucket (`DUE_SOON`, `AWAITING_ME`, `AT_RISK`)

**When** the tile count is compared with `total` from `GET /contracts?bucket=<bucket>`

**Then** the two numbers are equal

#### AC-2.18 [API] (NF) Summary is fast at pilot volume

**Given** 1,200 contracts in the database (Northstar's active volume, Q42)

**When** `GET /workspace/summary` is called 50 times

**Then** the 95th-percentile response time is under 500 ms on the local environment

---

## US-3 Contract list

### Happy Path

#### AC-3.1 [UI] (P) Each row shows title, supplier, notice deadline and bucket

**Given** Meera is on the workspace

**When** the list loads

**Then** each row shows the contract title, supplier name, notice deadline date and a bucket badge with text ("Due soon", "At risk" or "Expired"; no badge when none applies)

#### AC-3.2 [API] (P) Default order is nearest notice deadline, expired last

**Given** Meera is signed in

**When** `GET /api/v1/contracts` is called with no filter

**Then** the order is C2, C4, C1, C3, C5, C6

#### AC-3.3 [UI] (P) The first row is selected on load

**Given** no contract is selected

**When** the list loads

**Then** C2 is selected and its detail is shown in the detail panel

### Edge Cases

#### AC-3.4 [API] (E) Server-side paging of 25

**Given** 60 visible contracts

**When** `GET /api/v1/contracts?page=1` and then `page=3` are called

**Then** page 1 returns 25 items with `total` = 60, and page 3 returns 10 items

#### AC-3.5 [UI] (E) Load more fetches the next page

**Given** 60 visible contracts and the list shows "Load more (25 of 60)"

**When** the user clicks Load more

**Then** 50 rows are shown and the button reads "Load more (50 of 60)"

#### AC-3.6 [UI] (E) Empty register

**Given** no contracts exist

**When** the workspace loads

**Then** the list shows "No contracts registered yet" and the detail panel is empty

### Error States

#### AC-3.7 [UI] (E) List failure offers a retry

**Given** `GET /contracts` returns 500

**When** the workspace loads

**Then** the list shows "Contracts could not be loaded – Retry", and clicking Retry after the API recovers shows the 6 rows

### Non-Functional

#### AC-3.8 [UI] (NF) Workspace first view

**Given** the seed data on the local environment with browser cache cleared

**When** Meera signs in

**Then** tiles and the first page of the list are both visible within 2 seconds of the sign-in response (measured in browser DevTools Performance)

---

## US-4 Search

Search matches **contract reference, contract title and supplier name**, case-insensitive, anywhere in the text, after trimming spaces. It needs at least 2 characters and runs 300 ms after the user stops typing. It does **not** search owner names, supplier codes, ERP references or document text in MVP1.

### Happy Path

#### AC-4.1 [UI] (P) Search by supplier name

**Given** Meera sees all 6 contracts

**When** she types `apex` and stops typing for 300 ms

**Then** the list shows exactly 1 row: C1

#### AC-4.2 [UI] (P) Search by full reference

**Given** Meera sees all 6 contracts

**When** she types `NS-2026-0004`

**Then** the list shows exactly 1 row: C4

#### AC-4.3 [UI] (P) Search by partial reference

**Given** Meera sees all 6 contracts

**When** she types `0004`

**Then** the list shows exactly 1 row: C4

#### AC-4.4 [UI] (P) Search by title ignores letter case

**Given** Meera sees all 6 contracts

**When** she types `LICENCE`

**Then** the list shows exactly 1 row: C3

#### AC-4.5 [UI] (P) Leading and trailing spaces are ignored

**Given** Meera sees all 6 contracts

**When** she types `  apex  `

**Then** the list shows exactly 1 row: C1

#### AC-4.6 [API] (P) Search results keep the list order and paging

**Given** 30 test contracts whose titles contain `test`

**When** `GET /api/v1/contracts?q=test` is called

**Then** 25 items are returned in notice-deadline order with `total` = 30, and `page=2` returns the remaining 5

#### AC-4.7 [UI] (P) Search combines with a tile (AND)

**Given** the Due soon tile is selected

**When** Meera types `north`

**Then** the list shows exactly 1 row: C4

#### AC-4.8 [UI] (P) Clearing the tile keeps the search

**Given** the Due soon tile is selected and `north` is in the search box

**When** Meera clicks Due soon again

**Then** no tile is selected, `north` stays in the box, and the list shows exactly 1 row: C4

### Edge Cases

#### AC-4.9 [UI] (N) Fields outside the search scope do not match

**Given** Meera sees all 6 contracts

**When** she types `Kavya` (owner) and, separately, `SUP-0001` (supplier code)

**Then** each search shows 0 rows and "No contracts match '<term>'"

#### AC-4.10 [UI] (N) Search plus tile with no overlap

**Given** the At risk tile is selected

**When** Meera types `apex`

**Then** the list shows 0 rows and "No contracts match 'apex'"

#### AC-4.11 [UI] (N) One character does not search

**Given** the search box is empty

**When** Meera types `a`

**Then** no request is sent to `/contracts` with `q`, all 6 contracts stay listed, and the hint "Type at least 2 characters" is shown

#### AC-4.12 [UI] (N) Shortening a search back to one character restores the list

**Given** `apex` is in the box and 1 row is shown

**When** Meera deletes back to `a`

**Then** all 6 contracts are listed and the hint "Type at least 2 characters" is shown

#### AC-4.13 [UI] (N) No match offers Clear search

**Given** Meera sees all 6 contracts

**When** she types `zzzz`

**Then** the list shows "No contracts match 'zzzz'" with a "Clear search" button

#### AC-4.14 [UI] (P) Clear search restores the list

**Given** the no-match state from AC-4.13

**When** Meera clicks "Clear search"

**Then** the search box is empty and all 6 contracts are listed

#### AC-4.15 [UI] (E) Selection moves to the first result

**Given** C2 is selected

**When** Meera searches `apex`

**Then** C1 is selected and its detail is shown

### Error States

#### AC-4.16 [API] (N) API rejects a one-character search

**Given** Meera is signed in

**When** `GET /api/v1/contracts?q=a` is called

**Then** the API returns 422 `VALIDATION_ERROR` with a detail for the field `q`

#### AC-4.17 [API] (E) Special characters are treated as plain text

**Given** Meera is signed in

**When** `GET /api/v1/contracts?q=%_'";--` is called (URL-encoded)

**Then** the API returns 200 with 0 items, and no 500 error or SQL error appears in the server log

#### AC-4.18 [UI] (E) Search failure keeps the search term

**Given** `GET /contracts?q=apex` returns 500

**When** Meera types `apex`

**Then** the list shows "Contracts could not be loaded – Retry" and `apex` stays in the search box

### Non-Functional

#### AC-4.19 [API] (S) [SCOPED] Search never returns invisible contracts

**Given** `VISIBILITY_MODE=SCOPED` and Daniel cannot see C5

**When** he calls `GET /api/v1/contracts?q=meridian`

**Then** the API returns 200 with 0 items and `total` = 0, and the text "Meridian" does not appear anywhere in the response

#### AC-4.20 [API] (NF) Search speed

**Given** 1,200 contracts in the database

**When** `GET /api/v1/contracts?q=se` is called 50 times

**Then** the 95th-percentile response time is under 300 ms on the local environment

---

## US-5 Contract detail

### Happy Path

#### AC-5.1 [UI] (P) Owner

**Given** Meera selects C1

**When** the detail loads

**Then** Owner shows "Kavya Rao" and "IT Operations"

#### AC-5.2 [UI] (P) Key dates

**Given** Meera selects C1

**When** the detail loads

**Then** Expiry shows 31 Mar 2027 and Notice deadline shows 30 Jan 2027 with "63 days left · 60-day notice period"

#### AC-5.3 [UI] (P) Status and next action

**Given** Meera selects C1

**When** the detail loads

**Then** Status shows "In review" and Next action shows "Finance pricing confirmation", "Sofia Marques" and due 15 Dec 2026

#### AC-5.4 [UI] (P) Approvals in sequence order

**Given** Meera selects C1

**When** the detail loads

**Then** Approvals list, in order: Procurement · Meera Iyer · done, Legal · Daniel Weber · in review, Finance · Sofia Marques · pending

#### AC-5.5 [UI] (P) Current version label

**Given** Meera selects C1 (v3 APPROVED)

**When** the detail loads

**Then** Version shows "v3 · Approved version"

#### AC-5.6 [UI] (P) Recent activity, newest first

**Given** C1 has more than 10 audit events

**When** the activity loads

**Then** exactly 10 events are shown, newest first, each with an action label, the actor's name and a date

### Edge Cases

#### AC-5.7 [UI] (E) Passed notice deadline is shown in red

**Given** a live contract whose notice deadline was 5 days ago

**When** it is selected

**Then** the notice deadline reads "Notice deadline passed 5 days ago" in red

#### AC-5.8 [UI] (E) Expired contract

**Given** C6 is selected

**When** the detail loads

**Then** the notice deadline area reads "Expired · 30-day notice period"

#### AC-5.9 [UI] (E) No next action

**Given** C6 (no next action) is selected

**When** the detail loads

**Then** it shows "Next action: not set"

#### AC-5.10 [UI] (E) No approvers

**Given** C6 (no approvers) is selected

**When** the detail loads

**Then** the Approvals section shows "No approvers assigned"

#### AC-5.11 [UI] (E) Only a draft exists

**Given** C3 (v1 DRAFT only) is selected

**When** the detail loads

**Then** the version reads "v1 · Draft – not approved" with a warning icon

#### AC-5.12 [UI] (E) Draft newer than the approved version

**Given** C2 (v1 APPROVED, v2 DRAFT) is selected

**When** the detail loads

**Then** the version reads "v1 · Approved version" (BR-9: the approved version wins over a newer draft)

### Non-Functional

#### AC-5.13 [UI] (NF) Review contract is visibly unavailable

**Given** any contract is selected

**When** the detail loads

**Then** the "Review contract" button is disabled, shows "Coming in MVP2", sends no request when clicked, and is announced as disabled by a screen reader (`disabled` / `aria-disabled="true"`)

---

## US-6 View source

### Happy Path

#### AC-6.1 [UI] (P) The approved version opens by default

**Given** C1 has v1 SUPERSEDED, v2 SUPERSEDED and v3 APPROVED

**When** Meera clicks View source

**Then** the viewer opens read-only on v3, labelled "v3 · Approved version"

#### AC-6.2 [UI] (P) Version history lists every version

**Given** the viewer is open on C1

**When** Meera looks at the version history

**Then** v3, v2 and v1 are listed with their status (Approved, Superseded, Superseded), upload date and uploader

#### AC-6.3 [UI] (P) An earlier version carries a warning

**Given** the viewer is open on C1

**When** Meera selects v1

**Then** v1 is displayed with the banner "Superseded – not the current version"

#### AC-6.4 [API] (P) Each document view is audited

**Given** Meera opens C1 v3

**When** the audit events for C1 are read

**Then** one new `DOCUMENT_VIEWED` event exists with Meera as actor and version number 3

### Edge Cases

#### AC-6.5 [UI] (E) No document uploaded

**Given** C6 (no versions) is selected

**When** the detail loads

**Then** View source is disabled with the tooltip "No document uploaded"

#### AC-6.6 [UI] (E) DOCX renders inline

**Given** C3 (v1 is a DOCX file)

**When** Meera clicks View source

**Then** the document text is displayed inside the viewer without downloading

#### AC-6.7 [UI] (E) DOCX can be downloaded with its original name

**Given** the viewer shows C3 v1

**When** Meera clicks Download

**Then** the browser saves `Vertex_Licence_Renewal_v1.docx`

#### AC-6.8 [UI] (S) DOCX content is sanitised

**Given** a DOCX version whose text contains `<script>alert(1)</script>`

**When** it is rendered in the viewer

**Then** the text is shown as literal characters and no script runs

### Error States

#### AC-6.9 [API] (E) File missing from storage

**Given** a version row whose file content has been removed

**When** `GET /contracts/{id}/versions/{vid}/file` is called

**Then** the API returns 404 `FILE_NOT_FOUND`

#### AC-6.10 [UI] (E) Missing file message

**Given** the condition in AC-6.9

**When** Meera opens that version in the viewer

**Then** the viewer shows "Document unavailable – contact Procurement."

#### AC-6.11 [API] (E) Unknown version

**Given** C1 exists

**When** `GET /contracts/{C1}/versions/{random UUID}/file` is called

**Then** the API returns 404 `VERSION_NOT_FOUND`

### Non-Functional

#### AC-6.12 [API] (S) [SCOPED] No file bytes without visibility

**Given** `VISIBILITY_MODE=SCOPED` and Daniel cannot see C5

**When** he calls `GET /contracts/{C5}/versions/{C5 v1}/file`

**Then** the API returns 404 `CONTRACT_NOT_FOUND` and the response body contains no PDF bytes

---

## US-7 Supplier management

### Happy Path

#### AC-7.1 [API] (P) Create a supplier

**Given** Meera's token

**When** `POST /api/v1/suppliers` is called with `{"name":"Delta Consulting","country":"LU","category":"Consulting"}`

**Then** the API returns 201 with `supplier_code` "SUP-0008", `status` "ACTIVE" and an `ETag` header

#### AC-7.2 [API] (P) Supplier creation is audited

**Given** the call in AC-7.1

**When** the audit events are read

**Then** one `SUPPLIER_CREATED` event exists with Meera as actor and the new supplier code in its details

#### AC-7.3 [UI] (P) Register a supplier from the Suppliers screen

**Given** Meera is on Suppliers

**When** she clicks "Register new supplier", fills name, country and category, and saves

**Then** the modal closes and the new supplier appears in the table with a SUP code and status Active

#### AC-7.4 [UI] (P) Search suppliers by name or code

**Given** Meera is on Suppliers

**When** she types `SUP-0003` and, separately, `vertex`

**Then** each search shows exactly 1 row: Vertex Software

#### AC-7.5 [UI] (P) Filter suppliers by status

**Given** one supplier is INACTIVE

**When** Meera selects the "Inactive" filter

**Then** only that supplier is listed

#### AC-7.6 [UI] (P) Deactivate a supplier

**Given** Helix Print is Active

**When** Meera clicks Deactivate on its row

**Then** its status shows Inactive and the action changes to Activate

#### AC-7.7 [API] (P) Deactivating keeps existing contract links

**Given** Helix Print (linked to C6) is deactivated

**When** `GET /contracts/{C6}` is called

**Then** C6 still shows supplier Helix Print

### Edge Cases

#### AC-7.8 [API] (N) Name + country must be unique, ignoring case

**Given** "Apex IT Services" in LU exists

**When** a supplier named "APEX IT SERVICES" in LU is created

**Then** the API returns 409 `SUPPLIER_DUPLICATE`

#### AC-7.9 [API] (P) Same name in another country is allowed

**Given** "Apex IT Services" in LU exists

**When** "Apex IT Services" in DE is created

**Then** the API returns 201

#### AC-7.10 [API] (N) ERP reference must be unique

**Given** `ERP-VEND-10421` belongs to Apex

**When** a new supplier is created with `erp_reference` `ERP-VEND-10421`

**Then** the API returns 409 `ERP_REFERENCE_DUPLICATE`

#### AC-7.11 [API] (N) Inactive supplier cannot get a new contract

**Given** Helix Print is INACTIVE

**When** `POST /contracts` is called with Helix Print's `supplier_id`

**Then** the API returns 422 `SUPPLIER_INACTIVE`

### Error States

#### AC-7.12 [API] (N) Missing name

**Given** Meera's token

**When** `POST /suppliers` is called without `name`

**Then** the API returns 422 `VALIDATION_ERROR` with a detail for the field `name`

#### AC-7.13 [API] (N) Missing country

**Given** Meera's token

**When** `POST /suppliers` is called with `country` blank or null

**Then** the API returns 422 `VALIDATION_ERROR` with the message "Country is mandatory."

#### AC-7.14 [API] (N) Country is not an ISO code

**Given** Meera's token

**When** `POST /suppliers` is called with `country` `"Luxembourg"`, `"XX"` or `"ZZ"`

**Then** each returns 422 `VALIDATION_ERROR` with the message "Country must be a valid ISO 3166-1 alpha-2 code (for example, LU, DE, US)."

#### AC-7.15 [API] (N) Invalid contact email

**Given** Meera's token

**When** `POST /suppliers` is called with `contact_email` `"abc"`

**Then** the API returns 422 `VALIDATION_ERROR` with a detail for `contact_email`

#### AC-7.16 [UI] (N) Inline errors block saving

**Given** the Register supplier modal is open

**When** Meera clicks save with name empty and email `abc`

**Then** no request is sent, and both fields show an inline error with `aria-invalid="true"`

#### AC-7.17 [API] (E) Unknown supplier

**Given** Meera's token

**When** `GET /suppliers/{random UUID}` is called

**Then** the API returns 404 `SUPPLIER_NOT_FOUND`

#### AC-7.18 [UI] (E) Status change failure

**Given** `PATCH /suppliers/{id}` returns 500

**When** Meera clicks Deactivate

**Then** the row keeps its previous status and the message "Unable to update supplier status. Please try again." is shown

### Non-Functional: Security

#### AC-7.19 [API] (S) Only Procurement and Admin can write

**Given** a LEGAL, FINANCE, SECURITY or BUSINESS_OWNER token

**When** `POST /suppliers` or `PATCH /suppliers/{id}` is called

**Then** the API returns 403 `FORBIDDEN` and a `PERMISSION_DENIED` audit event is written

#### AC-7.20 [API] (S) All signed-in roles can read suppliers

**Given** a BUSINESS_OWNER token

**When** `GET /suppliers` is called

**Then** the API returns 200 with the supplier list

#### AC-7.21 [UI] (S) Write actions are hidden from read-only roles

**Given** Daniel (LEGAL) is signed in

**When** he opens Suppliers

**Then** "Register new supplier", Deactivate and Activate are not shown

### Simulated ERP supplier lookup (Q55, Q56, Q81)

ERP stays the supplier master. The MVP uses a simulated adapter (`backend/data/erp_suppliers.json`). Setting `ERP_MOCK_FAIL=true` simulates an outage. An ERP reference is optional (decision D); a supplier without one is shown as **Unverified**. When an ERP reference is given it must exist and the supplier name and country must match the ERP record.

#### AC-7.22 [API] (P) ERP search marks suppliers that are already registered

**Given** Apex IT Services is registered with ERP-VEND-10421 and Quantis Consulting is not

**When** Meera calls `GET /erp/suppliers?q=apex` and `?q=quantis`

**Then** Apex is returned with `already_registered` true and `supplier_code` SUP-0001; Quantis with `already_registered` false

#### AC-7.23 [API] (P) A supplier created from ERP is verified

**Given** ERP-VEND-10503 is Quantis Consulting, DE

**When** Meera creates that supplier with the same name, country and ERP reference

**Then** the API returns 201 with `erp_verified` true

#### AC-7.24 [API] (P) A manual supplier without ERP reference is unverified

**Given** Meera's token

**When** she creates "Local Plumbing Sarl" without `erp_reference`

**Then** the API returns 201 with `erp_verified` false

#### AC-7.25 [API] (N) An unknown ERP reference is rejected

**Given** Meera's token

**When** she creates a supplier with `erp_reference` "ERP-NOPE-1"

**Then** the API returns 422 `ERP_REFERENCE_NOT_FOUND`

#### AC-7.26 [API] (N) Name and country must match ERP

**Given** ERP-VEND-10503 is Quantis Consulting, DE

**When** Meera creates "Quantis Advisory", FR with that reference

**Then** the API returns 422 `ERP_DATA_MISMATCH` with details for `name` and `country`

#### AC-7.27 [API] (E) ERP outage

**Given** `ERP_MOCK_FAIL=true`

**When** Meera searches ERP, and separately creates a supplier with an ERP reference

**Then** both return 503 `ERP_UNAVAILABLE`

#### AC-7.28 [API] (S) Only Procurement and Admin can use the ERP lookup

**Given** a FINANCE token

**When** `GET /erp/suppliers?q=apex` is called

**Then** the API returns 403 `FORBIDDEN`

#### AC-7.29 [UI] (P) Selecting an ERP record fills the supplier form

**Given** the Register supplier dialog is open

**When** Meera searches ERP and selects Quantis Consulting

**Then** name, country, category, contacts and ERP reference are filled, "From ERP (simulated)" is shown, and an already registered ERP record is shown disabled as "Already registered as SUP-0001"

#### AC-7.30 [UI] (E) ERP outage shows Retry and manual entry still works

**Given** the ERP search fails with 503

**When** Meera searches

**Then** the error, "it will be marked Unverified" and a Retry button are shown, the form fields stay editable, and Retry runs the search again

#### AC-7.31 [UI] (P) Unverified suppliers are labelled in the Suppliers table

**Given** a supplier without ERP reference

**When** the Suppliers table renders

**Then** its ERP column shows an "Unverified" badge

---

## US-8 Contract creation

### Happy Path

#### AC-8.1 [API] (P) Create a contract

**Given** Meera's token, active supplier Apex and owner Kavya

**When** `POST /api/v1/contracts` is called with start 1 Apr 2024, expiry 31 Mar 2027, `notice_period_days` 60, type SERVICES, `category` IT_SERVICES

**Then** the API returns 201 with `contract_ref` "NS-2026-0008", `notice_deadline` "2027-01-30", `status` "DRAFT" and an `ETag` header

#### AC-8.2 [API] (P) Contract creation is audited

**Given** the call in AC-8.1

**When** the audit events are read

**Then** one `CONTRACT_CREATED` event exists with Meera as actor and "NS-2026-0008" in its details

#### AC-8.3 [UI] (P) The new contract appears in the workspace

**Given** the contract from AC-8.1 exists

**When** Meera opens the workspace

**Then** the list contains NS-2026-0008 with a Due soon badge (63 days)

#### AC-8.4 [UI] (P) Wizard step 1 creates the contract

**Given** Meera is on Create contract, step "Contract Details"

**When** she fills title, supplier, owner, type, category, dates and notice period and continues

**Then** the header shows "<ref> created", and the wizard moves to step 2 "Initial Document" showing the reference, title and calculated notice deadline

#### AC-8.5 [UI] (P) Finishing the wizard opens the new contract

**Given** Meera completes step 3

**When** the wizard closes

**Then** the workspace opens with the new contract selected in the detail panel

#### AC-8.6 [API] (P) Changing the notice period recalculates the deadline

**Given** C1 (notice 60, deadline 30 Jan 2027, Due soon)

**When** `PATCH /contracts/{C1}` sets `notice_period_days` to 120

**Then** `notice_deadline` becomes "2026-12-01" and `bucket` becomes "AT_RISK"

#### AC-8.7 [API] (P) Contract updates are audited

**Given** the call in AC-8.6

**When** the activity for C1 is read

**Then** one `CONTRACT_UPDATED` event lists `notice_period_days` as a changed field

### Edge Cases

#### AC-8.8 [API] (N) New contracts start as DRAFT or IN_REVIEW only

**Given** Meera's token

**When** `POST /contracts` is called with `status` APPROVED, SIGNED or ACTIVE

**Then** each returns 422 `INVALID_STATUS_TRANSITION`

#### AC-8.9 [UI] (N) Wizard offers only the allowed starting statuses

**Given** step 1 is open

**When** Meera opens the initial status list

**Then** it contains exactly "Draft" and "In review"

#### AC-8.10 [API] (N) Notice deadline cannot be set directly

**Given** Meera's token

**When** `POST /contracts` or `PATCH /contracts/{id}` includes `notice_deadline`

**Then** the API returns 422 `READ_ONLY_FIELD`

### Error States

#### AC-8.11 [API] (N) Expiry must be after start

**Given** Meera's token

**When** `POST /contracts` is called with expiry equal to or before start

**Then** the API returns 422 `INVALID_DATE_RANGE`

#### AC-8.12 [API] (N) Notice deadline cannot fall before start

**Given** start 1 Nov 2026, expiry 30 Nov 2026, notice 60 days

**When** `POST /contracts` is called

**Then** the API returns 422 `NOTICE_BEFORE_START`

#### AC-8.13 [UI] (N) Wizard shows date errors inline

**Given** step 1 with expiry before start

**When** Meera clicks continue

**Then** no request is sent and the message "Expiry date must be after start date." is shown

#### AC-8.14 [API] (N) Unknown supplier

**Given** Meera's token

**When** `POST /contracts` uses a `supplier_id` that does not exist

**Then** the API returns 422 `SUPPLIER_NOT_FOUND`

#### AC-8.15 [API] (N) Negative notice period

**Given** Meera's token

**When** `POST /contracts` is called with `notice_period_days` -1

**Then** the API returns 422 `VALIDATION_ERROR` with a detail for `notice_period_days`

#### AC-8.16 [API] (N) Currency must be a 3-letter code

**Given** Meera's token

**When** `POST /contracts` is called with `currency` "EURO"

**Then** the API returns 422 `VALIDATION_ERROR` with a detail for `currency`

#### AC-8.17 [UI] (N) Required fields in step 1

**Given** step 1 is empty

**When** Meera clicks continue

**Then** no request is sent and these messages are shown: "Please select an active supplier.", "Please select a contract owner."

#### AC-8.18 [UI] (E) Server error keeps the form

**Given** `POST /contracts` returns 500

**When** Meera submits step 1

**Then** the wizard stays on step 1 with all entered values kept and shows an error that starts "Failed to register contract"

### Category and legacy SharePoint location (Q13, Q53, Q56)

#### AC-8.22 [API] (N) Category is required on create

**Given** Meera's token

**When** `POST /contracts` is called without `category`

**Then** the API returns 422 `VALIDATION_ERROR` with a detail for the field `category`

#### AC-8.23 [API] (N) Category must come from the fixed list

**Given** Meera's token

**When** `POST /contracts` is called with `category` "IT services"

**Then** the API returns 422 `VALIDATION_ERROR`; accepted values are IT_SERVICES, SOFTWARE, CLOUD_HOSTING, FACILITIES, CONSULTING, LOGISTICS, PRINTING, EQUIPMENT, OTHER

#### AC-8.24 [API] (N) Legacy location must be an https link

**Given** Meera's token

**When** `POST /contracts` is called with `source_reference` `http://northstar.sharepoint.com/x`, `\\fileserver\contracts` or `https://a b`

**Then** each returns 422 `VALIDATION_ERROR` and no contract is created

#### AC-8.25 [API] (P) Legacy location is optional and returned when given

**Given** Meera's token

**When** one contract is created with `source_reference` `https://northstar.sharepoint.com/sites/procurement/contracts/x` and another without it

**Then** both return 201; the first returns that exact `source_reference`, the second returns `source_reference` null

#### AC-8.26 [API] (P) Category can be changed but not cleared

**Given** a contract with category CONSULTING

**When** PATCH sets `category` IT_SERVICES, and then a second PATCH sets `category` null

**Then** the first returns 200 with IT_SERVICES; the second returns 422 `VALIDATION_ERROR` and the category stays IT_SERVICES

#### AC-8.27 [API] (P) Existing contracts get a category from their supplier

**Given** a database created before migration `0007` where Apex IT Services has supplier category "IT Services"

**When** the migration is applied and `GET /contracts/{C1}` is called

**Then** C1's `category` is IT_SERVICES; contracts whose supplier category doesn't match the list get OTHER

#### AC-8.28 [UI] (P) Wizard pre-fills category from the supplier

**Given** step 1 is open and the category is empty

**When** Meera selects Orbit Logistics (supplier category "Logistics")

**Then** Contract category shows "Logistics"

#### AC-8.29 [UI] (P) A manually chosen category is kept

**Given** Meera has chosen category "Consulting"

**When** she then selects Apex IT Services as supplier

**Then** Contract category still shows "Consulting"

#### AC-8.30 [UI] (N) Wizard rejects a non-https legacy location

**Given** step 1 is otherwise complete

**When** Meera enters `http://northstar.sharepoint.com/contracts` in "Legacy location (SharePoint, reference only)" and clicks continue

**Then** no request is sent, the field has `aria-invalid="true"`, and "Legacy location must be an https:// link without spaces." is shown

#### AC-8.31 [UI] (P) Detail panel shows category, and the SharePoint link as reference only

**Given** C1 has category IT_SERVICES and a legacy SharePoint location

**When** Meera selects C1

**Then** the subtitle includes "IT Services", and below View source a small "Legacy SharePoint folder" link opens the stored URL in a new tab (`rel="noopener noreferrer"`) followed by "reference only. The controlled copy is the document under View source."

#### AC-8.32 [UI] (E) No legacy location recorded

**Given** C6 has no legacy location

**When** it is selected

**Then** no "Legacy SharePoint folder" link is shown

### Non-Functional

#### AC-8.19 [API] (S) Only Procurement and Admin can create or edit

**Given** a FINANCE token

**When** `POST /contracts` or `PATCH /contracts/{id}` is called

**Then** the API returns 403 `FORBIDDEN` and a `PERMISSION_DENIED` audit event is written

#### AC-8.20 [UI] (S) Create contract is hidden from read-only roles

**Given** Kavya (BUSINESS_OWNER) is signed in

**When** the sidebar loads

**Then** there is no "Create contract" entry, and opening its URL directly shows the workspace instead

#### AC-8.21 [API] (NF) Retrying step 1 does not create a second contract

**Given** `POST /contracts` succeeded with `Idempotency-Key` K but the response was lost

**When** the same body is sent again with key K

**Then** the API returns the original 201 body with the same `contract_ref` and the header `Idempotency-Replayed: true`, and only one contract exists

#### AC-8.33 [UI] (P) Wizard step 1 lets Procurement and Admin mark a contract as confidential

**Given** a Procurement or Admin user is on step 1 of the Create Contract wizard

**When** they check "Confidential" and submit step 1

**Then** `POST /api/v1/contracts` is called with `confidential: true` (and the checkbox is hidden when `canSetConfidential` is false)

#### AC-8.34 [UI] (P) Confidential badge appears in the contract list and detail panel

**Given** a contract with `confidential: true`

**When** the contract is rendered in the contract list and detail panel

**Then** both display a "Confidential" badge, whereas non-confidential contracts do not

### Editing after creation (CC-01)

Edit rules (decision A, 29 Nov 2026): while a contract is DRAFT or IN_REVIEW every field can be edited, and changing `start_date`, `effective_date`, `expiry_date`, `notice_period_days`, `value` or `currency` resets completed (DONE/RETURNED) reviews to PENDING. From APPROVED onwards only `title`, next action fields, `owner_user_id`, `category`, `source_reference`, `confidential`, `effective_date` and `status` can change. `effective_date` stays editable because SIGNED and ACTIVE require it (AC-10.23, AC-10.24). Only an Admin can turn `confidential` off (decision B).

#### AC-8.35 [API] (P) Title change while in review keeps completed reviews

**Given** C1 is IN_REVIEW and Meera's approval is DONE

**When** `PATCH /contracts/{C1}` changes only `title`

**Then** the API returns 200 with the new title and Meera's approval is still DONE

#### AC-8.36 [API] (P) Date change while in review resets completed reviews

**Given** C1 is IN_REVIEW and Meera's approval is DONE

**When** PATCH sets `expiry_date` to 2027-04-30

**Then** the API returns 200 with `notice_deadline` "2027-03-01", Meera's approval is PENDING, and the `CONTRACT_UPDATED` audit event lists her under `reset_approvals`

#### AC-8.36b [API] (E) Sending an unchanged date does not reset reviews

**Given** C1 is IN_REVIEW and Meera's approval is DONE

**When** PATCH sends `expiry_date` equal to the stored value

**Then** the API returns 200 and Meera's approval is still DONE

#### AC-8.37 [API] (N) Approved contract: value change needs an amendment

**Given** a contract in status APPROVED

**When** PATCH sets `value`

**Then** the API returns 422 `AMENDMENT_REQUIRED` with a detail for `value`, and the value is unchanged

#### AC-8.37b [API] (N) Active contract: expiry change needs an amendment, even alongside an allowed field

**Given** C5 is ACTIVE

**When** PATCH sets `expiry_date` and `title` together

**Then** the API returns 422 `AMENDMENT_REQUIRED` and neither field is changed

#### AC-8.38 [API] (P) Active contract: next action and category stay editable

**Given** C5 is ACTIVE

**When** PATCH sets `next_action_text` "Quarterly service review"

**Then** the API returns 200 with that next action

#### AC-8.39 [API] (N) Owner cannot be changed to an approver

**Given** Daniel is an approver on C1

**When** PATCH sets `owner_user_id` to Daniel

**Then** the API returns 422 `SELF_APPROVAL_NOT_ALLOWED` and the owner is unchanged

#### AC-8.40 [API] (S) Procurement cannot remove the confidential flag

**Given** Meera created a confidential contract

**When** she PATCHes `confidential` false

**Then** the API returns 403 `CONFIDENTIAL_UNSET_ADMIN_ONLY`, a `PERMISSION_DENIED` audit event is written with that error code, and the contract stays confidential

#### AC-8.41 [API] (P) Admin can remove the confidential flag

**Given** C7 is confidential

**When** the Admin PATCHes `confidential` false

**Then** the API returns 200 with `confidential` false

#### AC-8.42 [API] (P) Procurement can set the confidential flag

**Given** C1 is not confidential and Meera is an approver on it

**When** she PATCHes `confidential` true

**Then** the API returns 200 with `confidential` true

#### AC-8.43 [UI] (S) Edit and Upload new version are shown only to Procurement and Admin

**Given** a contract is selected

**When** the detail panel is shown to Procurement or Admin, and separately to Legal, Finance, Security or Business Owner

**Then** "Edit" and "Upload new version" are present for the first group and absent for the second

#### AC-8.44 [UI] (P) Edit sends only the changed fields with the current version

**Given** the Edit dialog is open on C1 (version 4)

**When** Meera changes only the title and clicks "Save changes"

**Then** exactly one PATCH is sent with body `{"title": "<new title>"}` and `If-Match: "4"`

#### AC-8.45 [UI] (P) Approved contract: dates and commercial fields are read-only

**Given** the Edit dialog is open on an APPROVED contract

**When** it renders

**Then** start date, expiry date, notice period, value and currency are disabled with "Approved – change through an amendment", while title and effective date stay editable

#### AC-8.46 [UI] (S) Only an Admin can untick Confidential

**Given** the Edit dialog is open on a confidential contract

**When** a non-Admin opens it, and separately an Admin opens it

**Then** the checkbox is disabled with "Only an Admin can remove the confidential flag." for the non-Admin and enabled for the Admin

#### AC-8.47 [UI] (P) Review reset needs confirmation

**Given** C1 is IN_REVIEW with 1 completed review

**When** Meera changes the expiry date and clicks "Save changes"

**Then** no request is sent and "Saving resets 1 completed review to Pending…" is shown; clicking "Confirm and save" sends the PATCH

#### AC-8.48 [UI] (E) Stale version shows a reload prompt

**Given** another user changed the contract after the dialog opened

**When** Meera saves

**Then** "This contract was changed by someone else. Reload to see the latest version." and a Reload button are shown, and her typed values stay in the form

#### AC-8.49 [UI] (N) Invalid date range is blocked in the dialog

**Given** the Edit dialog is open

**When** Meera sets the expiry date before the start date and saves

**Then** no request is sent and "Expiry date must be after start date." is shown

### Resume, Back and duplicate warning (CC-01 backlog)

#### AC-8.50 [API] (P) A new contract without document or approvers is marked incomplete

**Given** Meera creates a contract and uploads nothing

**When** the create response and `GET /contracts` are read

**Then** `setup_incomplete` is true in both

#### AC-8.51 [API] (P) Complete or non-draft contracts are not marked incomplete

**Given** the seed data

**When** `GET /contracts` is called

**Then** C3 (IN_REVIEW, document and approvers) and C6 (ACTIVE, no document) both have `setup_incomplete` false

#### AC-8.52 [API] (P) Duplicate check finds the same supplier and type

**Given** C1 is an open SERVICES contract with Apex

**When** Meera calls `GET /contracts/duplicate-check?supplier_id={Apex}&contract_type=SERVICES`

**Then** the response lists exactly NS-2026-0001

#### AC-8.53 [API] (P) Duplicate check finds a similar title with another type

**Given** C1 "Apex IT Services – Support Renewal"

**When** the check is called for Apex with `contract_type=LICENCE` and title "Apex IT Services Support Renewal 2027"

**Then** NS-2026-0001 is listed

#### AC-8.54 [API] (E) Expired contracts are not duplicates

**Given** C6 (Helix Print, SUPPLY) expired on 15 Nov 2026

**When** the check is called for Helix Print with `contract_type=SUPPLY`

**Then** the response is empty

#### AC-8.55 [API] (S) The duplicate check never reveals a confidential contract

**Given** C7 is confidential and Meera is not assigned to it

**When** Meera and then the Admin call the check for Lexis Partners with `contract_type=SERVICES`

**Then** Meera gets an empty list with no "Lexis" text anywhere in the response; the Admin gets NS-2026-0007

#### AC-8.56 [API] (P) The duplicate acknowledgement is audited

**Given** Meera creates a contract with `duplicate_acknowledged` true

**When** the `CONTRACT_CREATED` audit event is read

**Then** its details contain `duplicate_acknowledged: true`

#### AC-8.57 [API] (S) Only Procurement and Admin can run the duplicate check

**Given** a LEGAL token

**When** the check is called

**Then** the API returns 403 `FORBIDDEN`

#### AC-8.58 [UI] (P) Continue setup appears only for an incomplete contract

**Given** Procurement selects a contract

**When** `setup_incomplete` is true, and separately false

**Then** "Continue setup" is shown in the first case and absent in the second

#### AC-8.59 [UI] (P) The list marks incomplete contracts

**Given** a list row with `setup_incomplete` true

**When** the list renders

**Then** the row shows a "Setup incomplete" badge

#### AC-8.60 [UI] (P) Resuming without a document opens the upload step

**Given** an incomplete contract with no document

**When** Meera clicks "Continue setup"

**Then** the wizard opens on step 2 "Initial Document" and offers no Back to step 1 (details are changed with Edit)

#### AC-8.61 [UI] (P) Resuming with a document opens the approvers step with existing approvers

**Given** an incomplete contract with a document and Daniel already assigned

**When** Meera clicks "Continue setup"

**Then** the wizard opens on step 3 with Daniel pre-filled, and a Back button to step 2

#### AC-8.62 [UI] (P) Back to step 1 then saving again updates, never creates a second contract

**Given** Meera created a contract in step 1 and is on step 2

**When** she clicks Back, changes the title and clicks "Save changes & Continue to Document"

**Then** exactly one create request and one update request (with the new title) have been sent

#### AC-8.63 [UI] (P) Possible duplicate warning needs an acknowledgement

**Given** the duplicate check returns NS-2026-0001 for the chosen supplier and type

**When** Meera fills step 1

**Then** a "Possible duplicate" banner lists NS-2026-0001; saving without ticking "This is not a duplicate" sends nothing and asks for confirmation; after ticking, the create request carries `duplicate_acknowledged: true`

#### AC-8.64 [UI] (P) No warning when there is no possible duplicate

**Given** the duplicate check returns nothing

**When** Meera saves step 1

**Then** no banner is shown and the create request has no `duplicate_acknowledged` field

---

## US-9 Document versions

### Happy Path

#### AC-9.1 [API] (P) Upload a new draft version

**Given** C1 has v1, v2 and v3

**When** a valid PDF is uploaded to `POST /contracts/{C1}/versions` with `version_status` DRAFT

**Then** the API returns 201 with `version_no` 4, `version_status` "DRAFT" and a 64-character `sha256`

#### AC-9.2 [API] (P) Earlier versions are never changed

**Given** the upload in AC-9.1

**When** `GET /contracts/{C1}/versions` is called

**Then** v1, v2 and v3 have the same status, file name and `sha256` as before the upload

#### AC-9.3 [API] (P) Upload is audited

**Given** the upload in AC-9.1

**When** the audit events for C1 are read

**Then** one `VERSION_UPLOADED` event exists with `version_no` 4 and the file name

#### AC-9.4 [UI] (P) Wizard step 2 uploads the first document

**Given** step 2 "Initial Document" is open for a new contract

**When** Meera chooses a PDF and clicks "Upload & Continue to Approvers"

**Then** the wizard moves to step 3 and the contract detail later shows "v1 · Draft – not approved"

#### AC-9.5 [UI] (P) Step 2 can be skipped

**Given** step 2 is open

**When** Meera clicks "Skip for now"

**Then** the wizard moves to step 3 and the contract has no versions

#### AC-9.6 [API] (P) New draft resets earlier review decisions

**Given** C4 has Meera's approval DONE and v1 APPROVED

**When** a new DRAFT is uploaded to C4

**Then** Meera's approval returns to PENDING and the upload audit event lists her approval as reset

### Edge Cases

#### AC-9.7 [API] (N) A version cannot be uploaded as already approved

**Given** Meera's token

**When** a file is uploaded with `version_status` APPROVED

**Then** the API returns 422 `VERSION_APPROVAL_REQUIRES_REVIEW` and no version is created

#### AC-9.8 [UI] (N) Wizard offers DRAFT only

**Given** step 2 is open

**When** Meera opens the version status list

**Then** the only option is "DRAFT (Working draft)"

#### AC-9.9 [API] (N) Signed copy needs completed reviews and an approved version

**Given** C2 (Meera and Daniel PENDING)

**When** a file is uploaded with `is_signed` true

**Then** the API returns 422 `SIGNED_COPY_REQUIRES_APPROVAL`

#### AC-9.10 [API] (E) Two uploads at once get consecutive numbers

**Given** C4 has v1 only

**When** two uploads to C4 are sent at the same moment, each with the current `If-Match`

**Then** one returns 201 with `version_no` 2 and the other returns 409 `STALE_CONTRACT_VERSION`; no version number is duplicated or skipped

### Error States

#### AC-9.11 [API] (N) Unsupported file type

**Given** Meera's token

**When** a `.exe`, a `.png`, or an `.exe` renamed to `.pdf` is uploaded

**Then** each returns 415 `UNSUPPORTED_FILE_TYPE` and no version is created

#### AC-9.12 [API] (N) File over 20 MB

**Given** Meera's token

**When** a 21 MB PDF is uploaded

**Then** the API returns 413 `FILE_TOO_LARGE`

#### AC-9.13 [API] (N) Empty file

**Given** Meera's token

**When** a 0-byte file is uploaded

**Then** the API returns 422 `EMPTY_FILE`

#### AC-9.14 [UI] (N) Wizard rejects bad files before upload

**Given** step 2 is open

**When** Meera picks a `.png`, then a 0-byte PDF, then a 21 MB PDF

**Then** no request is sent and the messages are "Only PDF or DOCX files are supported.", "Selected file is empty (0 bytes).", "File exceeds the 20 MB maximum limit." respectively

#### AC-9.15 [API] (E) Storage failure leaves nothing behind

**Given** the document store fails on write

**When** a valid PDF is uploaded to C4

**Then** the API returns 503 `STORAGE_UNAVAILABLE`, no version row exists, and the next successful upload gets `version_no` 2

### Non-Functional: Security

#### AC-9.16 [API] (S) Only Procurement and Admin can upload

**Given** a LEGAL token

**When** a version is uploaded

**Then** the API returns 403 `FORBIDDEN` and a `PERMISSION_DENIED` audit event is written

### Upload new version after creation (CC-01)

#### AC-9.17 [UI] (P) Upload new version is hidden on signed, active and terminated contracts

**Given** Procurement selects C5 (ACTIVE)

**When** the detail panel is shown

**Then** "Upload new version" is absent and "Edit" is present

#### AC-9.18 [UI] (P) Reset warning before uploading

**Given** C1 has 1 completed review and Meera has chosen a valid PDF in the Upload new version dialog

**When** she clicks "Upload new version"

**Then** no upload is sent and "Uploading a new draft resets 1 completed review to Pending" is shown; clicking "Confirm upload" sends the upload as DRAFT with the contract's If-Match

#### AC-9.19 [UI] (P) No warning when nothing would be reset

**Given** a contract with no completed reviews

**When** Meera chooses a valid PDF and clicks "Upload new version"

**Then** the upload is sent straight away

#### AC-9.20 [UI] (N) Same file checks as the wizard

**Given** the Upload new version dialog is open

**When** Meera chooses a 0-byte PDF

**Then** "Selected file is empty (0 bytes)." is shown and nothing is uploaded

---

## US-10 Approver assignment and approval controls

### Happy Path

#### AC-10.1 [API] (P) Assign approvers

**Given** C6 has no approvers

**When** `PUT /contracts/{C6}/approvers` assigns Meera (PROCUREMENT, PENDING) and Sofia (FINANCE, PENDING)

**Then** the API returns 200 with 2 approvals in sequence 1 and 2

#### AC-10.2 [API] (P) A new approver sees the contract as awaiting them

**Given** the assignment in AC-10.1

**When** Sofia's summary is calculated

**Then** her `awaiting_me` rises from 2 to 3

#### AC-10.3 [API] (P) Assignment is audited with before and after

**Given** the assignment in AC-10.1

**When** the audit events for C6 are read

**Then** one `APPROVERS_ASSIGNED` event exists whose details include the previous list (empty) and the added approvers

#### AC-10.4 [UI] (P) Wizard step 3 assigns approvers

**Given** step 3 "Assign Approvers" is open

**When** Meera adds Legal · Daniel and Finance · Sofia and submits

**Then** the wizard closes and the detail panel shows both approvers as pending

#### AC-10.5 [API] (P) Updating the list keeps existing decisions

**Given** C1 has Meera DONE, Daniel IN_REVIEW, Sofia PENDING

**When** PUT sends Meera, Daniel and Sofia again with Sofia's due date changed

**Then** Meera is still DONE, all three keep their approval IDs, and only Sofia's due date changed

#### AC-10.6 [API] (P) An undecided approver can be replaced

**Given** C2 has Meera PENDING and Daniel PENDING

**When** PUT sends Meera and Nina (LEGAL) instead of Daniel

**Then** the API returns 200, Daniel's approval is removed, Nina's is added, and the audit event lists Daniel under removed and Nina under added

### Edge Cases

#### AC-10.7 [API] (N) Owner cannot be an approver

**Given** Kavya owns C1

**When** PUT includes Kavya as an approver

**Then** the API returns 422 `SELF_APPROVAL_NOT_ALLOWED` and C1's approvers are unchanged

#### AC-10.8 [UI] (N) Owner is not offered as an approver

**Given** step 3 for a contract owned by Kavya

**When** Meera opens the approver user list

**Then** Kavya is not in it

#### AC-10.9 [API] (N) Same user twice

**Given** Meera's token

**When** PUT lists Sofia twice

**Then** the API returns 422 `DUPLICATE_APPROVER`

#### AC-10.10 [API] (N) Unknown or inactive user

**Given** Meera's token

**When** PUT includes a user ID that does not exist or is deactivated

**Then** the API returns 422 `USER_NOT_FOUND`

#### AC-10.11 [API] (S) Assignment cannot record a decision

**Given** Meera's token

**When** PUT sets an approver's status to DONE or RETURNED

**Then** the API returns 422 `VALIDATION_ERROR` and no approval status changes

#### AC-10.12 [API] (S) A decided approver cannot be removed

**Given** C1 where Meera's approval is DONE

**When** PUT omits Meera

**Then** the API returns 409 `DECIDED_APPROVER_LOCKED` and no approval on C1 is added, removed or changed

#### AC-10.13 [API] (N) Approvers are locked on signed, active or terminated contracts

**Given** C5 (ACTIVE)

**When** PUT is called for C5

**Then** the API returns 422 `APPROVALS_LOCKED`

### Approval controls (API only; no UI buttons in MVP1)

#### AC-10.14 [API] (P) Assigned approver records a decision

**Given** Daniel is IN_REVIEW on C1

**When** he calls `POST /contracts/{C1}/approvers/decision` with `decision` DONE

**Then** the API returns 200 and Daniel's approval is DONE

#### AC-10.15 [API] (P) The decision is audited with the version

**Given** the decision in AC-10.14

**When** the audit events for C1 are read

**Then** one `APPROVAL_DECIDED` event exists with Daniel as actor, `previous_status` IN_REVIEW and `version_no` 3

#### AC-10.16 [API] (P) Last approval promotes the draft and supersedes the old version

**Given** C2 has v1 APPROVED and v2 DRAFT, and Meera has already decided DONE

**When** Daniel decides DONE

**Then** v2 becomes APPROVED, v1 becomes SUPERSEDED, and C2's status becomes APPROVED

#### AC-10.17 [API] (S) Unassigned users cannot decide

**Given** Nina is not an approver on C1

**When** she posts a decision on C1

**Then** the API returns 403 `FORBIDDEN` and a `PERMISSION_DENIED` event is written

#### AC-10.18 [API] (S) Owner cannot decide on their own contract

**Given** Kavya owns C1 and has been made an approver on C1 outside PUT (data fixture)

**When** Kavya posts a decision on C1

**Then** the API returns 422 `SELF_APPROVAL_NOT_ALLOWED`

#### AC-10.19 [API] (N) Nothing to approve

**Given** C6 has approvers but no document

**When** an approver posts `decision` DONE

**Then** the API returns 422 `NO_DOCUMENT_TO_APPROVE`

#### AC-10.20 [API] (E) Decision on an outdated version is rejected

**Given** Daniel reviewed C2 v2 and Meera then uploads v3

**When** Daniel posts DONE with `expected_version_id` = v2's ID

**Then** the API returns 409 `STALE_CONTRACT_VERSION` and his approval is unchanged

#### AC-10.21 [API] (S) APPROVED needs completed reviews

**Given** C1 has approvals that are not all DONE

**When** `PATCH /contracts/{C1}` sets `status` APPROVED

**Then** the API returns 422 `REVIEWS_INCOMPLETE`

#### AC-10.22 [API] (S) SIGNED or ACTIVE needs a signed copy

**Given** a contract with all approvals DONE and an APPROVED version but no signed copy

**When** PATCH sets `status` SIGNED

**Then** the API returns 422 `SIGNED_COPY_REQUIRED`

#### AC-10.23 [API] (S) SIGNED or ACTIVE needs an effective date

**Given** the contract in AC-10.22 now has a signed copy but no effective date

**When** PATCH sets `status` SIGNED

**Then** the API returns 422 `EFFECTIVE_DATE_REQUIRED`

#### AC-10.24 [API] (S) ACTIVE cannot start before the effective date

**Given** the contract is SIGNED with effective date 1 Jan 2027

**When** PATCH sets `status` ACTIVE

**Then** the API returns 422 `EFFECTIVE_DATE_IN_FUTURE`

#### AC-10.25 [API] (P) Full path to ACTIVE succeeds

**Given** all approvals DONE, an APPROVED version, a signed copy uploaded and effective date 28 Nov 2026

**When** PATCH sets `status` SIGNED and then ACTIVE

**Then** both calls return 200 and the contract status is ACTIVE

### Non-Functional: Security

#### AC-10.26 [API] (S) Only Procurement and Admin can assign

**Given** a BUSINESS_OWNER token

**When** PUT is called

**Then** the API returns 403 `FORBIDDEN` and a `PERMISSION_DENIED` event is written

### Manage approvers after creation (CC-01)

#### AC-10.27 [UI] (S) Manage approvers is shown only to Procurement and Admin, and not on signed, active or terminated contracts

**Given** a contract is selected

**When** the Approvals panel is shown to Procurement/Admin on an IN_REVIEW contract, and separately to other roles or on C5 (ACTIVE)

**Then** "Manage approvers" is present only in the first case

#### AC-10.28 [UI] (S) Decided approvers are locked

**Given** C1 where Meera's approval is DONE

**When** the Manage approvers dialog opens

**Then** Meera's row is read-only with "Decision recorded – cannot be removed" and has no remove button, while Daniel's pending row can be removed

#### AC-10.29 [UI] (N) The owner is not offered as an approver

**Given** Kavya owns C1

**When** Meera adds an approver row and opens the user list

**Then** Kavya is not in the list

#### AC-10.30 [UI] (P) Saving sends the full ordered list with the current version

**Given** the Manage approvers dialog is open on C1 (version 4)

**When** Meera clicks "Save approvers"

**Then** one PUT is sent with both approvers in sequence 1 and 2 and `If-Match: "4"`; Meera's decided row is sent as PENDING and the server keeps her DONE decision (AC-10.5)

#### AC-10.31 [UI] (E) Server rejection is shown in the dialog

**Given** the server answers 409 `DECIDED_APPROVER_LOCKED`

**When** Meera saves

**Then** the server message is shown in the dialog and it stays open

---

## US-11 Admin user management and email validation

### Happy Path

#### AC-11.1 [API] (P) Search and filter users

**Given** the Admin token

**When** `GET /admin/users?q=legal&role=LEGAL&active=true` is called

**Then** exactly Daniel Weber and Nina Patel are returned

#### AC-11.2 [API] (P) Password hashes are never returned

**Given** the Admin token

**When** `GET /admin/users` and `GET /admin/users/{id}` are called

**Then** no response contains the key `password_hash` or any bcrypt string

#### AC-11.3 [API] (P) Create a user who can then sign in

**Given** the Admin token

**When** `POST /admin/users` creates `Eva.Lang@Northstar.test` with role FINANCE and an 8-character password

**Then** the API returns 201 with email `eva.lang@northstar.test` (lower case), and signing in with that email and password returns 200

#### AC-11.4 [API] (P) User creation is audited without the password

**Given** the call in AC-11.3

**When** the audit events are read

**Then** one `USER_CREATED` event exists and its details do not contain the password

#### AC-11.5 [API] (P) Edit role and department

**Given** Nina is LEGAL in Legal

**When** the Admin PATCHes her role to FINANCE and department to Finance

**Then** the API returns 200 with the new values and a `USER_UPDATED` event is written

#### AC-11.6 [API] (P) Reset password

**Given** Nina's current password works

**When** the Admin PATCHes a new password for her

**Then** sign-in with the old password returns 401 and with the new password returns 200, and the `USER_UPDATED` event does not contain either password

#### AC-11.7 [UI] (P) Users screen create and edit

**Given** the Admin is on Users

**When** they create a user and then edit the same user's department in the modal

**Then** the table shows the new user with the updated department

### Edge Cases

#### AC-11.8 [API] (N) Duplicate email in any letter case

**Given** `daniel.weber@northstar.test` exists

**When** `POST /admin/users` uses `DANIEL.WEBER@northstar.test`

**Then** the API returns 409 `USER_EMAIL_DUPLICATE`

#### AC-11.9 [API] (N) Password shorter than 8 characters

**Given** the Admin token

**When** a user is created with a 7-character password

**Then** the API returns 422 `VALIDATION_ERROR` with a detail for `password`

#### AC-11.10 [API] (S) Admin cannot deactivate themselves

**Given** the Admin is signed in

**When** they PATCH their own account to `active` false

**Then** the API returns 409 `SELF_DEACTIVATION_FORBIDDEN`

#### AC-11.11 [API] (S) Admin cannot change their own role

**Given** the Admin is signed in

**When** they PATCH their own role to PROCUREMENT

**Then** the API returns 409 `SELF_ROLE_CHANGE_FORBIDDEN`

### Error States: email validation (applies to Login, Supplier and User)

#### AC-11.12 [API] (N) Invalid email format is rejected everywhere

**Given** each of `abc`, `user@nodot`, `us er@northstar.test` and a 255-character address

**When** each is sent to `/auth/login`, `POST /suppliers` (`contact_email`) and `POST /admin/users`

**Then** every call returns 422 `VALIDATION_ERROR` with a field-level detail for the email field

#### AC-11.13 [UI] (N) Invalid email is blocked in the form

**Given** the Login screen, the Register supplier modal and the User modal

**When** `user@nodot` is entered and the form is submitted

**Then** no request is sent and the email field shows an inline error with `aria-invalid="true"`

### Non-Functional: Security

#### AC-11.14 [API] (S) Admin endpoints are Admin-only

**Given** a PROCUREMENT, LEGAL, FINANCE, SECURITY or BUSINESS_OWNER token

**When** any `/admin/users` endpoint is called

**Then** the API returns 403 `FORBIDDEN`

#### AC-11.15 [UI] (S) Users screen is hidden from non-admins

**Given** Meera (PROCUREMENT) is signed in

**When** the sidebar loads

**Then** there is no "Users" entry

### User lookup for pickers (CC-15)

#### AC-11.16 [API] (S) User lookup returns no email

**Given** Meera (PROCUREMENT) is signed in

**When** she calls `GET /api/v1/users/lookup` (optionally `?role=LEGAL`)

**Then** the API returns 200 with the active users, sorted by name, each as exactly `{id, full_name, role, department}` with no `email`; inactive users are excluded; `role` filters by role. The delegate picker shows `full_name (department)`. – `test_ac_11_16_user_lookup_returns_active_users_without_email`, `test_admin_create_search_filter_and_duplicate_email`, `it("AC-16.42 …")` (label)

#### AC-11.17 [API] (S) Old path removed, lookup needs a session

**Given** any signed-in user, and a caller without a token

**When** they call `GET /api/v1/users` and `GET /api/v1/users/lookup` without a token

**Then** the first returns 404 (the path no longer exists) and the second returns 401. – `test_ac_11_17_old_users_path_is_gone_and_lookup_needs_a_token`

---

## US-12 In-app notifications and simulated email log (CC-03)

Spec: `docs/specs/CC-03-notifications.md` · Decision: `docs/adr/0010-notifications-in-app-and-simulated-email.md` · Discovery: Q76, Q81, OD-6.

Every notification below is written twice in one transaction: an in-app row in `notifications` and a `SIMULATED` row in `email_log` (no real email is sent). Both are deduplicated by `(recipient, dedupe_key)`.

### Happy Path

#### AC-12.1 [API] (P) Assigning a PENDING approver notifies that approver

**Given** NS-2026-0003 has approvers Meera and Lucas

**When** Meera sends `PUT /contracts/{id}/approvers` adding Sofia (FINANCE, `PENDING`) with the current `If-Match`

**Then** Sofia has one `APPROVAL_ASSIGNED` notification and one `SIMULATED` email log entry for NS-2026-0003, addressed to her email

**And** Meera and Lucas, who were already assigned, are not notified again

#### AC-12.2 [API] (P) Returning a contract notifies the owner

**Given** Lucas is a PENDING approver on NS-2026-0003 (owner Kavya)

**When** Lucas submits `RETURNED` with the note "Security terms missing"

**Then** Kavya has one `CONTRACT_RETURNED` notification whose body contains the note, and one `SIMULATED` email log entry

#### AC-12.3 [API] (P) 90 / 60 / 30-day reminders fire once per threshold

**Given** today is Saturday 28 Nov 2026 and the seed data

**When** Admin calls `POST /notifications/run-reminders`

**Then** the owner and the next-action owner of each non-expired contract with 0–90 days to its notice deadline get one reminder for the **tightest** threshold crossed: C2 (19 days) → `NOTICE_REMINDER_30` to Tom and Meera, C4 (38 days) → `NOTICE_REMINDER_60`, C1 (63) and C3 (84) → `NOTICE_REMINDER_90` (no 60/90 burst for a 19-day contract)

**And** the expired contract C6 gets no reminder

**And** calling the endpoint again creates no new notifications or emails (`milestone_notifications = 0`, `emails_logged = 0`, `duplicates_skipped` = the first run's count); the dedupe key is `NOTICE_REMINDER_<n>:<contract_id>:<notice_deadline>`, so changing the dates allows the reminder again

**And** each run records a `REMINDERS_RUN` audit event with the summary

#### AC-12.4 [API] (P) Monday escalation to Procurement & Admin, once per ISO week

**Given** today is Monday 30 Nov 2026 (Europe/Luxembourg)

**When** reminders run

**Then** every active PROCUREMENT and ADMIN user who can see the contract gets one `ESCALATION` for each non-expired contract that is At risk (≤ 30 days to notice, including a passed notice deadline) or has a PENDING / IN_REVIEW review past its due date – here C2 for Meera and Admin, with dedupe key `ESCALATION:<contract_id>:2026-W49`

**And** a second run in the same ISO week adds nothing; Business owners, Legal, Finance and Security are not escalation recipients

**And** on Monday 7 Dec 2026 C2 escalates again (`2026-W50`) and the body mentions the overdue review (Meera's was due 3 Dec 2026); on any other weekday no escalation is created

#### AC-12.5 [API] (P/C) Mark as read uses optimistic locking; read-all marks everything

**Given** Tom has an unread notification at `version` 1

**When** he calls `POST /notifications/{id}/read` without `If-Match` → **Then** 428 `IF_MATCH_REQUIRED`

**When** he sends `If-Match: "7"` → **Then** 409 `STALE_NOTIFICATION_VERSION`

**When** he sends `If-Match: "1"` → **Then** 200 with `read_at` set, `version` 2, `ETag: "2"`, `unread_count` drops by one and a `NOTIFICATION_READ` audit event is recorded

**And** `POST /notifications/read-all` marks all of the caller's visible unread notifications read (each `version` + 1), returns `{ "updated": n }`, and `GET /notifications?unread_only=true` is then empty

### Non-Functional: Security

#### AC-12.6 [API] (S) Notifications and email log enforce visibility and ownership

**Given** a notification or email about a contract

**Then** `GET /notifications` and `GET /email-log` only return rows whose contract passes `visibility_predicate` for the caller (including `confidential`); a notification Meera holds about confidential C7, which she is not assigned to, is not listed

**And** Admin sees all email log rows; any other user sees only rows with `to_user_id` = themselves

**And** a confidential At-risk contract escalates to Admin but not to Meera (Procurement, unassigned)

**And** marking another user's notification read returns 404 `NOTIFICATION_NOT_FOUND` and records `PERMISSION_DENIED`; calls without a token return 401

#### AC-12.9 [API] (S) Only Procurement and Admin can run reminders

**Given** Kavya (BUSINESS_OWNER)

**When** she calls `POST /notifications/run-reminders`

**Then** the API returns 403 `FORBIDDEN` and records `PERMISSION_DENIED`

### UI

#### AC-12.7 [UI] (P) Header bell with unread badge, list and mark read

**Given** a signed-in user with notifications

**Then** the header shows a bell next to the profile button, labelled "Notifications, N unread" with a numeric badge (9+ above nine); no badge when everything is read

**When** the bell is clicked **Then** a "Notifications" panel lists the newest 20 (unread first in bold) with event label, time and the contract reference; Escape or an outside click closes it and focus returns to the bell

**And** clicking the contract reference filters the workspace to that reference, selects the contract and marks the notification read

**And** "Mark as read" sends `If-Match` with the notification's version; "Mark all as read" calls read-all and is disabled when nothing is unread; an empty list says "You're all caught up."; "View email log" opens the Email log page; the list refreshes every 60 seconds

#### AC-12.8 [UI] (P/S) Simulated Email Log page

**Given** any signed-in user

**When** they choose **Email log** in the sidebar (`/email-log`)

**Then** a "Simulated Email Log" table shows Sent, To, Subject + preview, Contract, Event, Status (`SIMULATED`), Dedupe key and ID – the caller's own emails for non-admins, all visible emails for Admin – with paging and the empty state "No simulated emails yet."

**And** PROCUREMENT and ADMIN see a **Run reminders** button that shows the run summary; other roles do not see it

---

## US-X Cross-cutting criteria

### Concurrency and retries (Q62–Q64)

#### AC-X.1 [API] (E) Update without If-Match is refused

**Given** Meera's token

**When** `PATCH /contracts/{C1}` is called without an `If-Match` header

**Then** the API returns 428 `IF_MATCH_REQUIRED` and C1 is unchanged

#### AC-X.2 [API] (E) Stale update does not overwrite newer work

**Given** two users read C1 at version N and user A saves a title change (C1 is now N+1)

**When** user B saves a different title with `If-Match: "N"`

**Then** the API returns 409 `STALE_CONTRACT_VERSION` and C1 keeps user A's title

#### AC-X.3 [API] (N) Malformed If-Match

**Given** Meera's token

**When** PATCH is called with `If-Match: "abc"`

**Then** the API returns 422 `INVALID_IF_MATCH`

#### AC-X.4 [API] (N) Reusing an idempotency key with a different body

**Given** `POST /contracts` succeeded with key K

**When** a different body is sent with key K

**Then** the API returns 409 `IDEMPOTENCY_KEY_REUSED` and no second contract is created

#### AC-X.5 [UI] (E) Conflict message on a stale save

**Given** another user changed a supplier after Meera loaded it

**When** Meera saves her edit

**Then** she sees a message that the record was changed by another user and her values stay in the form

### Error format and audit

#### AC-X.6 [API] (NF) One error shape for every failure

**Given** any 4xx or 5xx response from `/api/v1`

**When** the body is read

**Then** it is `{"error": {"code", "message", "details": []}}` and contains no stack trace or SQL text

#### AC-X.7 [API] (NF) Audit history cannot be edited

**Given** the application database role used by the API

**When** an UPDATE or DELETE on `audit_events` is attempted with it

**Then** the database refuses the statement

### Accessibility

#### AC-X.8 [UI] (NF) Keyboard-only use

**Given** a keyboard and no mouse

**When** the user tabs through the workspace

**Then** tiles, search, list rows, View source and the viewer's close button can each be reached and activated with Tab, Enter or Space, and focus is always visible

#### AC-X.9 [UI] (NF) Status never shown by colour alone

**Given** the workspace with seed data

**When** bucket badges and the notice deadline are displayed

**Then** each carries text ("Due soon", "At risk", "Expired", "passed N days ago") in addition to colour

#### AC-X.10 [UI] (NF) Automated accessibility check

**Given** the workspace, Suppliers, Create contract and Users screens

**When** each is scanned with axe DevTools (WCAG 2.1 AA rules)

**Then** there are zero serious or critical violations

---

## Coverage Matrix

| Story | P | N | E | S | NF |
|---|---|---|---|---|---|
| US-1 Sign-in & visibility | 1.1–1.4 | 1.7, 1.8 | 1.9–1.11 | 1.5, 1.6, 1.12–1.15 | – |
| US-2 Tiles | 2.1–2.5 | – | 2.6–2.16 | via 1.5 | 2.17, 2.18 |
| US-3 List | 3.1–3.3 | – | 3.4–3.7 | via 1.5 | 3.8 |
| US-4 Search | 4.1–4.8, 4.14 | 4.9–4.13, 4.16 | 4.15, 4.17, 4.18 | 4.19 | 4.20 |
| US-5 Detail | 5.1–5.6 | – | 5.7–5.12 | via 1.13 | 5.13 |
| US-6 View source | 6.1–6.4 | – | 6.5–6.7, 6.9–6.11 | 6.8, 6.12 | – |
| US-7 Suppliers | 7.1–7.7, 7.9, 7.22–7.24, 7.29, 7.31 | 7.8, 7.10–7.16, 7.25, 7.26 | 7.17, 7.18, 7.27, 7.30 | 7.19–7.21, 7.28 | – |
| US-8 Contract creation | 8.1–8.7, 8.25–8.29, 8.31, 8.35, 8.36, 8.38, 8.41, 8.42, 8.44, 8.45, 8.47, 8.50–8.53, 8.56, 8.58–8.64 | 8.8–8.17, 8.22–8.24, 8.30, 8.37, 8.37b, 8.39, 8.49 | 8.18, 8.32, 8.36b, 8.48, 8.54 | 8.19, 8.20, 8.40, 8.43, 8.46, 8.55, 8.57 | 8.21 |
| US-9 Versions | 9.1–9.6, 9.17–9.19 | 9.7–9.9, 9.11–9.14, 9.20 | 9.10, 9.15 | 9.16 | – |
| US-10 Approvers & controls | 10.1–10.6, 10.14–10.16, 10.25, 10.30 | 10.7–10.10, 10.13, 10.19, 10.29 | 10.20, 10.31 | 10.11, 10.12, 10.17, 10.18, 10.21–10.24, 10.26–10.28 | – |
| US-11 Admin users | 11.1–11.7 | 11.8, 11.9, 11.12, 11.13 | – | 11.10, 11.11, 11.14–11.17 | – |
| US-12 Notifications & email log | 12.1–12.5, 12.7, 12.8 | – | 12.3 (dedupe), 12.4 (ISO week) | 12.6, 12.8, 12.9 | – |
| US-13 Renewal workflow & review UI | 13.1, 13.4, 13.7, 13.8, 13.9, 13.12, 13.14, 13.15 | 13.3, 13.4, 13.5, 13.12 | 13.2, 13.5, 13.6, 13.8, 13.10, 13.13 | 13.3, 13.5, 13.6, 13.7, 13.8, 13.11 | – |
| US-16 Unified ReviewCycle (CC-06) | 16.1, 16.5, 16.13, 16.24, 16.28, 16.30, 16.33–16.44 | 16.1, 16.5, 16.13, 16.33, 16.37 | 16.13, 16.24, 16.35, 16.39 | 16.5, 16.12, 16.24, 16.42 | – |
| US-22 Northstar Assistant (CC-11, CC-13) | 22.1, 22.2, 22.4, 22.6, 22.8, 22.13–22.19 | – | 22.14 | 22.3, 22.5, 22.7, 22.9–22.12 | 22.15 |
| US-23 Portfolio overview (CC-12) | 23.1, 23.6–23.10, 23.12, 23.13 | 23.2 | 23.14, 23.15 | 23.3, 23.4, 23.5, 23.11 | 23.16 |
| US-24 Operational hardening (CC-14, CC-15) | 24.4, 24.6, 24.10, 24.14, 24.16, 24.22 | – | 24.5, 24.7, 24.15, 24.17 | 24.1–24.3, 24.8, 24.9, 24.11–24.13, 24.18–24.20 | 24.21 |
| US-25 My reviews queue (CC-18) | 25.1–25.3 | – | – | – | – |
| US-X Cross-cutting | – | X.3, X.4 | X.1, X.2, X.5 | – | X.6–X.10 |

## US-16 Unified ReviewCycle workflow (CC-06, ADR-0012)

- **AC-16.1..AC-16.4 [API] (P/N)** Explicit entry gate & readiness: `POST /contracts` enforces initial status `DRAFT`; `GET /contracts/{id}/review-cycles/current` computes required roles (`LEGAL` always; `FINANCE` when effective value `> FINANCE_REVIEW_THRESHOLD` [default `100000`]; `SECURITY` for `IT_SERVICES`/`SOFTWARE`/`CLOUD_HOSTING`), default due date (`notice_deadline - 14d` clamped `>= tomorrow`), and `blocking_reasons`; `POST /review-cycles/{id}/submit` fails (`422 SUBMIT_PRECONDITIONS_NOT_MET`) until document uploaded, required roles assigned, and due dates valid; unsubmitted `OPEN` cycles never trigger `Awaiting me`.
- **AC-16.5..AC-16.12 [API] (P/N/S)** Sequential execution, `Reject`, Admin block, and Delegation: approving step 1 promotes step 2 (`PENDING` → `IN_REVIEW`, moving `Awaiting me`); approving final step sets cycle & bound version `APPROVED`; `REJECT` (with mandatory `decision_category` + `decision_reason`) permanently closes the cycle (and returns `INITIAL_APPROVAL` contracts to `DRAFT`); `ADMIN` is blocked from deciding steps or renewal outcomes (`403 ADMIN_CANNOT_APPROVE`, audited `PERMISSION_DENIED`); `POST /review-cycles/{id}/steps/{step_id}/delegate` transfers to another active user of the same role (non-owner, not already on cycle) and audits `REVIEW_STEP_DELEGATED`.
- **AC-16.13..AC-16.23 [API] (P/N/E)** Return & resubmit loop + signed activation: `RETURN` (with mandatory category + reason) moves cycle to `RETURNED` and notifies owner; `POST /review-cycles/{id}/resubmit` fails (`422`) without either a new document version OR a written `owner_response` per returned step; selective re-review keeps unaffected `APPROVED` steps (`new version` resets `LEGAL`, `SECURITY` if IT/Software/Cloud, and `RETURNED`; commercial terms change resets `FINANCE`; dates/notice/auto-renewal change resets `LEGAL` + `FINANCE`); uploading `is_signed=true` on an `APPROVED` `INITIAL_APPROVAL` contract automatically sets `status = ACTIVE` and `effective_date = today` if unset (O3).
- **AC-16.24..AC-16.27 [API] (P/E/S)** Amendment auto-apply & Renewal outcome/notice: approving an `AMENDMENT` cycle updates contract terms (`value`, `currency`, `start_date`, `expiry_date`, `notice_period_days`, `uplift`, `auto_renewal`) while preserving `ACTIVE` status; approving a `RENEWAL` cycle permits non-reviewer Owner/`PROCUREMENT` (never `ADMIN`) to record `RENEW` / `RENEGOTIATE` / `TERMINATE` (`POST /review-cycles/{id}/renewal-decision`) followed by notice proof (`POST /review-cycles/{id}/notice`, setting `notice_on_time` and transitioning `TERMINATE` → `TERMINATED`); `GET /review-cycles/due?days=N` respects `visibility_predicate`.
- **AC-16.28..AC-16.32 [API] (P/S)** Deadlines & notifications: `POST /notifications/run-reminders` emits `REVIEW_DUE_SOON` 2 days before `due_date` (deduplicated per `(step_id, due_date)`) and `REVIEW_ESCALATED` to contract owner and visible active `PROCUREMENT` users when a step is overdue or `notice_deadline <= 14d` away with an unclosed cycle.
- **AC-16.33..AC-16.44 [UI] (P/N/E/S)** Unified UI (`ReviewCyclePanel`, `ReviewPanelModal`, modals): displays one panel with round history toggle, Submit disabled with explicit blocking reasons when incomplete, delegated/overdue/signed-copy prompts, Reviewer modal with document link, "what changed" diff card, key-terms card (with `uplift` & `auto_renewal`), role checklists, Approve / Return / 2-step Reject, current-round-only `"Recorded: …"` banner, Admin read-only enforcement, `OpenCycleModal`, `DelegateStepModal`, `ResubmitCycleModal`, `RenewalOutcomeModal`, and `RecordNoticeModal`.

## US-13 Renewal workflow and review UI (CC-04)

- **AC-13.1 [API] (P)** Owner, Procurement, or Admin can start a renewal on an eligible `APPROVED` / `SIGNED` / `ACTIVE` contract (C8 `NS-2026-0008`); sets next action to `"Renewal review"`, audits `RENEWAL_STARTED`, and replays idempotently via `Idempotency-Key`.
- **AC-13.2 [API] (E)** Starting a second open renewal case on the same contract returns `409 RENEWAL_ALREADY_OPEN`.
- **AC-13.3 [API] (N/S)** `IN_REVIEW`/`DRAFT` contracts return `422 RENEWAL_NOT_ELIGIBLE`, >120d notice window returns `422 RENEWAL_WINDOW_NOT_OPEN`, invisible/confidential contracts return `404`, and unauthorized roles return `403 FORBIDDEN` + `PERMISSION_DENIED`.
- **AC-13.4 [API] (P/N)** `PUT /renewals/{id}/reviewers` rejects contract owner/starter (`422 REVIEWER_CONFLICT`), requires at least one `FINANCE` or `LEGAL` (`422 REVIEWER_ROLE_REQUIRED`), sets `IN_REVIEW`, binds `contract_version_id`, and notifies reviewers.
- **AC-13.5 [API] (N/E/S)** Only an assigned reviewer may decide (`403 PERMISSION_DENIED`); `RETURNED` without reason returns `422 RETURN_REASON_REQUIRED` (R2); stale `expected_version_id` returns `409 DOCUMENT_CHANGED`; `DONE`/`RETURNED` records `version_no` in `RENEWAL_REVIEW_DECIDED` audit.
- **AC-13.6 [API] (E/S)** `POST /renewals/{id}/resubmit` (B2) is allowed only for `PROCUREMENT`/`ADMIN` when `OPEN` after a return (`409` otherwise, `403` for other roles); resets reviews to `PENDING` on the current version and audits `RENEWAL_RESUBMITTED`. R2 (`422 RETURN_REASON_REQUIRED`) is also enforced on `POST /contracts/{id}/approvers/decision`.
- **AC-13.7 [API] (P/S)** `POST /renewals/{id}/recommendation` is allowed only for the contract owner and only after all reviews are `DONE` (`409 REVIEWS_NOT_COMPLETE` otherwise).
- **AC-13.8 [API] (P/E/S)** `POST /renewals/{id}/decision` allows `PROCUREMENT`/`ADMIN` (including the starter per B3) who is not the recommender or a reviewer (`403 SELF_DECISION_NOT_ALLOWED` otherwise); `RENEW` updates `expiry_date` and `notice_period_days`; a second decision returns `409 RENEWAL_ALREADY_DECIDED`.
- **AC-13.9 [API] (P)** `RENEGOTIATE` closes the case (`DECIDED`) with next action `"Renegotiate terms - upload new draft"`; `TERMINATE` sets next action `"Send termination notice"` while keeping status `ACTIVE` until notice is recorded.
- **AC-13.10 [API] (E)** `POST /renewals/{id}/notice` records `sent_at`, `method`, `reference`, sets `notice_on_time`, transitions `TERMINATE` contracts to `TERMINATED`, and rejects a second notice with `409 NOTICE_ALREADY_RECORDED`.
- **AC-13.11 [API] (S)** `GET /renewals/due?days=90` respects `visibility_predicate` and returns due contracts with `renewal_state` (`none` / `open` / `decided`).
- **AC-13.12 [UI] (P/N)** Review panel displays supplier, amount, due date, version + View source, requires reason on Return, sends `If-Match` + `expected_version_id` on Approve, and shows the recorded outcome.
- **AC-13.13 [UI] (E)** Review panel displays a stale-version warning when `contract_version_id` differs from `current_version.id`.
- **AC-13.14 [UI] (P)** `RenewalSection` gates actions by role and renders the notice-sent proof with an **On time** / **Late** badge.
- **AC-13.15 [UI] (P)** `ContractList` renders the `"Renewal open"` badge for open renewal cases, and `submitApprovalDecision` sends `If-Match`.

## Notes

**Assumptions**

- Expected values assume today = 28 Nov 2026 and a freshly seeded database (8 contracts C1–C8, including C8 `NS-2026-0008` added by R5/CC-04). Tests that create data (AC-7.1, AC-8.1) assume they run first on that database; otherwise SUP and NS numbers shift by the number of records created.
- AC-2.6 to AC-2.10, AC-3.4, AC-4.6 and the 1,200-contract performance criteria use dedicated fixtures, not the 8 seed contracts.
- Performance thresholds are for the local demo environment only.

**Open questions (to confirm with the business owner before MVP2)**

- ~~**Return without a reason.**~~ Closed in CC-04 (R2 / OD-3): `422 RETURN_REASON_REQUIRED` is enforced on both contract approvals and renewal reviews.
- ~~**Supplier code and ERP reference in contract search**~~ Closed in CC-07 (OD-4 decided): `GET /contracts?q=` now matches `Supplier.supplier_code` and `Supplier.erp_reference` (`AC-17.7`); `AC-4.9` covers fields still outside scope (e.g. owner email).
- **Visibility mode.** `VISIBILITY_MODE=SCOPED` is now the default, and the `confidential` contract flag is implemented (Q58, Q59). Both `SCOPED` and `ALL` modes are tested.

**Follow-up to this rewrite**

- ~~Update `02-User-Stories.md` so each story links to its section here instead of carrying its own headline AC IDs.~~ Done in CC-02.
- Rename pytest and Vitest tests so each test name carries the AC ID it proves (for example `test_ac_4_16_api_rejects_one_char_search`).
- Version 1.1 of this file is kept in git history (removed in CC-02).

---

## US-17 Contract page and findability (CC-07)

- **AC-17.1 [UI/API] (P/S)** Contract page (`/contracts/:id`) loads by URL for a visible contract; for an invisible or unknown id, shows `"Not found or you don't have access"` and the API returns `404` (audited `PERMISSION_DENIED` when the contract exists).
- **AC-17.2 [UI] (P)** Lifecycle stepper shows the current stage with `aria-current="step"`; overlay chip shows `"Amendment in progress"` or `"Renewal in progress"` when a cycle is open; blocked suppliers show a red warning banner.
- **AC-17.3 [UI] (P)** Contract page tabs (`Overview`, `Documents`, `Reviews`, `Amendments`, `Activity`) are reachable via keyboard arrow keys (`ArrowLeft`/`ArrowRight`/`Home`/`End`) and URL hash (`#overview`..`#activity`); reload preserves the active tab.
- **AC-17.4 [UI] (P)** Notification bell items and Email log rows with a `contract_id` navigate to `/contracts/:id`; browser back/forward works.
- **AC-17.5 [API/UI] (P/S)** `GET /contracts/{id}/amendments` returns approved `AMENDMENT` cycles with `changed_fields` (`field`, `from`, `to`), `requested_by`, and `approvers`; Amendments tab shows `"No amendments yet"` when empty.
- **AC-17.6 [API/UI] (P/N)** `GET /contracts` supports repeatable `status` and `category`, `supplier_id`, `owner_id`, `mine`, `value_min`, `value_max`, `sort` (`notice_deadline`, `expiry_date`, `value`, `title`, `updated_at`), and `order` (`asc`/`desc`); filters combine with AND; unknown sort returns `422 INVALID_SORT_FIELD`. Filter state syncs with URL query string.
- **AC-17.7 [API] (P/N)** Search `q` matches `Supplier.supplier_code` (`SUP-nnnn`) and `Supplier.erp_reference` (`AC-4.9` updated so out-of-scope fields like owner email do not match).
- **AC-17.8 [API/UI] (S)** `GET /contracts/export.csv` exports the filtered visible list (UTF-8 with BOM, max 5,000 rows), excludes confidential contracts for unassigned users, and audits `CONTRACTS_EXPORTED` with `row_count`.
- **AC-17.9 [UI] (P/N/S)** When the contract is **At risk** or **Due soon**, is `APPROVED`/`SIGNED`/`ACTIVE` and has no open cycle, the contract header shows **Start renewal** to the Owner, Procurement and Admin; it opens the existing Open review cycle dialog with purpose `RENEWAL`. It is hidden for other roles and for contracts outside those buckets, and disabled with a reason when the supplier is `BLOCKED` (5 Dec 2026). – `it("AC-17.9 …")` ×3

---

## US-18 Supplier 360 and lifecycle (CC-07, ADR-0013)

- **AC-18.1 [API] (P)** Manual suppliers (no `erp_reference`) start in `ONBOARDING`; ERP-verified suppliers start in `ACTIVE` (S5).
- **AC-18.2 [API] (P/N)** `POST /suppliers/{id}/status` enforces `ONBOARDING → ACTIVE`, `ACTIVE ⇄ BLOCKED`, `ACTIVE ⇄ INACTIVE` (`422 INVALID_SUPPLIER_TRANSITION` otherwise) and requires a 10–300 char reason for `BLOCKED`, `INACTIVE`, and leaving `BLOCKED` (`422 SUPPLIER_REASON_REQUIRED`). `PATCH /suppliers/{id}` supports `ACTIVE ⇄ INACTIVE` for back-compat and `risk_rating`/`risk_note` updates.
- **AC-18.3 [API] (N/S)** Deactivating (`INACTIVE`) a supplier with live contracts (`IN_REVIEW`, `APPROVED`, `SIGNED`, `ACTIVE`) returns `409 SUPPLIER_HAS_LIVE_CONTRACTS`, with `details.live_contract_refs` containing only contracts visible to the actor.
- **AC-18.4 [API] (N)** Non-`ACTIVE` suppliers cannot get new contracts (`422 SUPPLIER_INACTIVE` naming the status). `BLOCKED` suppliers cannot open `AMENDMENT`/`RENEWAL` cycles or record `RENEW` (`422 SUPPLIER_BLOCKED`); `RENEGOTIATE` and `TERMINATE` remain allowed.
- **AC-18.5 [API/UI] (S)** Non-write roles see no lifecycle or risk controls on Supplier 360; API calls return `403 FORBIDDEN` + `PERMISSION_DENIED` audit.
- **AC-18.6 [API/UI] (S)** `GET /suppliers/{id}/overview` and `GET /suppliers` `visible_contract_count` exclude invisible confidential contracts from counts, contract lists, and per-currency totals.
- **AC-18.7 [API/UI] (P)** `GET /suppliers/{id}/activity` returns newest-first `SUPPLIER` audit events including `SUPPLIER_STATUS_CHANGED` and `SUPPLIER_RISK_UPDATED`.
- **AC-18.8 [API/UI] (P)** Supplier 360 **Active value** sums only visible, valued `SIGNED` and `ACTIVE` contracts that are not expired, grouped by currency, matching the Portfolio overview live-value rule.


---

## US-19 Document management and text extraction (CC-08, ADR-0014)

- **AC-19.1 [API] (P/N)** `ISO_CERTIFICATE` and `INSURANCE_CERTIFICATE` require `expiry_date` (`422 EXPIRY_DATE_REQUIRED` when missing); with `expiry_date`, created as v1 current.
- **AC-19.2 [API] (P)** Uploading a new version (`POST /documents/{id}/versions`, `If-Match`, `Idempotency-Key`) marks the previous version `superseded_at`, increments `current_version_no`, and only the current version is searchable.
- **AC-19.3 [API] (P/S)** Contract owner can upload attachments to their own contract; a Business Owner who does not own the contract receives `403 FORBIDDEN` + `PERMISSION_DENIED` audit (M4).
- **AC-19.4 [API/UI] (P/S)** Non-Procurement/Admin users cannot upload or archive Library documents (`403` / controls hidden), and can list and view them in Library (M1).
- **AC-19.5 [API] (S)** `FINANCIAL_STATEMENT` supplier documents are visible only to `PROCUREMENT`, `FINANCE`, and `ADMIN`; other roles receive `404 DOCUMENT_NOT_FOUND` with the same body as an unknown ID (M3).
- **AC-19.6 [API] (S)** Confidential contract attachments inherit `visibility_predicate` in SQL and never appear in `/documents`, `/documents/search`, or error details for unassigned users (M8).
- **AC-19.7 [API/UI] (P/N)** Uploading a file with the same SHA-256 to the same active owner returns `409 DUPLICATE_FILE` with the existing document ID (if visible); resending with `acknowledge_duplicate=true` succeeds and is audited.
- **AC-19.8 [API] (P/N)** `POST /documents/{id}/archive` requires a 3–300 char reason (`PROCUREMENT`/`ADMIN`, `If-Match`); archived documents are hidden from default lists and `/documents/search`, visible with `include_archived=true` to Procurement/Admin, while versions and audit remain.
- **AC-19.9 [API] (P)** Background text extraction parses PDFs per page (`pypdf`) and DOCX per heading section (`python-docx`); image-only PDFs become `NO_TEXT`; extractor failures do not block upload (`201`, status `FAILED`, audited `TEXT_EXTRACTED`).
- **AC-19.10 [API/UI] (P/S)** `GET /documents/search?q=...` (≥3 chars) searches visible active current documents and current contract agreements, returning snippets ≤240 chars with page/section and version, and audits `DOCUMENT_SEARCHED` with `query_length` and `result_count` only.
- **AC-19.11 [API/UI] (P)** `run-reminders` sends `COMPLIANCE_EXPIRING` (60/30 days) and `COMPLIANCE_EXPIRED` (≤0 days) once per document + milestone to active Procurement users (in-app + simulated email); expired compliance sets `compliance_expired=true` on supplier list and Supplier 360 without changing supplier status or risk rating (M5).
- **AC-19.12 [UI] (P)** Document dialogs trap focus and close on `Escape`; compliance status chips use text + icon; drag-and-drop upload includes a keyboard-accessible file button.

---

## US-20 Contract knowledge assistant (RAG with citations) (CC-10, ADR-0015, ADR-0016)

- **AC-20.1 [API/UI] (P)** `POST /api/v1/rag/query` returns grounded answers with numbered citations (`title`, `owner_label`, `version_no`, `version_status`, `page_no`/`section`, `snippet`, `score`), mode badge (`hybrid`/`keyword`), and `answer_kind` (`extractive`/`generated`). *UI part superseded by US-22 (CC-11): the Ask panel that showed it was removed in CC-15; the assistant renders the same response (AC-22.x). The API part stays covered by the backend RAG tests.*
- **AC-20.2 [API] (P)** K5 version rule: superseded agreement versions are excluded; signed versions take precedence over approved, which take precedence over latest draft; archived managed documents are excluded.
- **AC-20.3 [API/UI] (S)** Non-leakage: confidential contracts/attachments and restricted `FINANCIAL_STATEMENT` documents never leak to unauthorized users; absent and unauthorized queries return identical `found: false` (`"This is not in the documents you can access."`, `citations: []`). *UI part superseded by US-22 (CC-11), as for AC-20.1.*
- **AC-20.4 [API] (S)** Invisible `contract_id` scope returns `404 CONTRACT_NOT_FOUND` (identical body to unknown ID) and audits `PERMISSION_DENIED`.
- **AC-20.5 [API] (S)** `RAG_QUERY` audit records `question_length`, `result_count`, `chunk_ids`, `mode`, `answer_kind`, and `client` — never the question text.
- **AC-20.6 [API] (P)** Keyword fallback: when `embedder` or vector column is unavailable, retrieval degrades cleanly to `keyword` mode (`pg_trgm`) and returns cited answers.
- **AC-20.7 [API] (S)** Optional Groq generation (`ANSWER_PROVIDER=groq`): rejects answers with missing or out-of-range `[n]` citations, never sends chunks from confidential contracts (`reason: "confidential_source"`), and falls back to extractive on 429/5xx/timeout.
- **AC-20.11–AC-20.16 [DB/RLS] (S)** PostgreSQL `FORCE ROW LEVEL SECURITY` on `northstar.document_chunks` enforces `can_read_document_chunk`: blocks C7 for Meera, allows for Admin, returns 0 rows when `app.user_id` is unset/unknown, reflects step revocation/restoration, matches application predicates with 0 mismatches across all seeded users × chunks, and denies `ALTER TABLE ... DISABLE ROW LEVEL SECURITY` to `northstar_app`.
- **AC-20.17 [Unit] (P)** Query embeddings use `query_embed`, passages `passage_embed`; wrong output dimension (≠ 384) raises a clear error.
- **AC-20.18 [Eval] (P)** 8-question golden set achieves `hit@5 >= 7/8` for `structure_recursive` in `hybrid` mode and reports `hit@1` / `hit@5` across strategies and modes.

---

## US-21 MCP tools and confirmation gate (CC-10, ADR-0017)

- **AC-21.1 [MCP] (S)** Stdio MCP server (`backend/mcp_server/`) exposes exactly 6 tools (`get_contract`, `list_due_renewals`, `list_my_pending_reviews`, `get_supplier`, `search_contract_documents`, `start_renewal`); none approves, signs, rejects, returns, decides, uploads, or changes supplier status.
- **AC-21.2 [MCP] (S)** All MCP calls authenticate via `POST /auth/login`, send `X-Northstar-Client: mcp`, re-login once on 401, and pass API errors (`CONTRACT_NOT_FOUND`, `SUPPLIER_BLOCKED`, etc.) through unchanged without retry loops on bad credentials.
- **AC-21.3 [MCP] (S)** `start_renewal` without `confirm=True` returns a preview with zero writes or audit events; with `confirm=True` and `Idempotency-Key`, creates one `OPEN` `RENEWAL` cycle and audits `REVIEW_CYCLE_CREATED` + `MCP_ACTION_CONFIRMED` with `client: "mcp"`.

---

## US-22 Northstar Assistant (chatbot) (CC-11, ADR-0018)

- **AC-22.1 [UI] (P)** Floating Assistant launcher appears on every signed-in page (never on login); `Ctrl + /` toggles the panel; `Escape` closes it and returns focus to the launcher.
- **AC-22.2 [API/UI] (P)** `"What is due for renewal in the next 60 days?"` (Meera) routes to `list_due_renewals(days=60)` and renders rows matching `GET /review-cycles/due?days=60`.
- **AC-22.3 [API] (S)** Data tools (`list_due_renewals`, `list_my_pending_reviews`) for Daniel (`LEGAL`, `SCOPED`) exclude confidential `NS-2026-0007` and match his REST API lists.
- **AC-22.4 [API] (P)** `"What is awaiting my review?"` returns only contracts where the user holds the active `IN_REVIEW` step.
- **AC-22.5 [API] (S)** `get_contract` for an invisible contract returns the identical `"couldn't find a contract you can access"` message as a non-existent ref with zero leaked metadata.
- **AC-22.6 [API/UI] (P)** Follow-up questions (e.g. `"and for Meridian?"`) are rewritten by `GroqRouter` into `standalone_question` and shown as `"Searched for: …"`.
- **AC-22.7 / AC-22.10 [API] (S)** `GroqRouter` sends only user questions (up to 6), scope type, and tool catalogue to Groq — never document text, tool results, or assistant answers.
- **AC-22.8 [API] (P)** Groq HTTP errors, 429, timeouts, unknown tools, or invalid arguments fall back cleanly to `RulesRouter` (`router: "rules"`, HTTP 200).
- **AC-22.9 [API/UI] (S)** Write requests (`"Approve …"`, `"start renewal …"`, `"block …"`) route to `refuse` with a client-built deep link and zero DB/audit writes.
- **AC-22.11 [API] (S)** `ASSISTANT_TURN` audit records `route`, `router`, `tool_name`, `arg_keys`, `result_count`, `rewrite_used`, `answer_kind` — never question or answer text.
- **AC-22.12 [API] (S)** Invisible contract scope returns `404 CONTRACT_NOT_FOUND` and audits `PERMISSION_DENIED`.
- **AC-22.13 [UI] (P)** Conversation state lives in browser memory only and clears on `"New chat"`, sign-out, or reload.
- **AC-22.14 [API/UI] (P)** Ambiguous contract/supplier lookups return up to 5 visible candidates; clicking one re-queries with its exact ref/code.
- **AC-22.15 [UI] (P)** Panel works at 375–1440 px, keyboard-only, `prefers-reduced-motion`, and announces newest answers via `aria-live="polite"`.
- **AC-22.16 [UI] (P)** (CC-13) The contract card shows Supplier, Status, Notice deadline and Days to notice from the `get_contract` result; it never shows placeholder Owner/Expiry fields.
- **AC-22.17 [API] (P)** (CC-13) When `GroqRouter` picks `get_contract` for a clause question (e.g. `"What is the notice period for NS-2026-0001?"`), the turn routes to `search_documents` with the standalone question; a plain lookup (`"Show contract NS-2026-0001"`) still routes to `get_contract`.
- **AC-22.18 [UI] (P)** (CC-13) With a contract scope chip active, suggested prompts name that contract's ref and none names another contract.
- **AC-22.19 [UI] (P)** (CC-13) Without a scope, the existing four suggestions are shown.

---

## US-23 Portfolio overview dashboard (CC-12, ADR-0019)

Phase 1 (demo 6 Dec 2026). Every figure is computed for the signed-in user's visible contracts only (`visibility_predicate`). Backend tests: `backend/tests/test_dashboard_summary.py`; UI tests: `frontend/src/test/Dashboard.test.tsx`.

- **AC-23.1 [UI] (P)** Every signed-in role sees **Overview** as the first sidebar item; the page shows "Portfolio overview" and "As of <business date>". – `it("AC-23.1 …")` (Procurement, Business Owner, Admin)
- **AC-23.2 [API] (N)** `GET /dashboard/summary` without a session → `401`. – `test_ac_23_2_requires_session`
- **AC-23.3 [API] (S)** `at_risk` and `awaiting_me` equal `GET /workspace/summary` for the same user and day (5 users × `ALL`/`SCOPED`). – `test_ac_23_3_at_risk_and_awaiting_me_equal_workspace_summary`
- **AC-23.4 [API] (S)** A confidential contract the user is not assigned to is not counted in any KPI, not included in any `live_value` amount and not listed in `needs_action` (unassigned Procurement, `ALL` and `SCOPED`); Admin sees it counted. – `test_ac_23_4_confidential_contract_not_counted_for_unassigned_procurement`
- **AC-23.5 [API] (S)** A Business Owner's figures include only contracts visible to them (`VISIBILITY_MODE=SCOPED`). – `test_ac_23_5_business_owner_scoped_sees_only_own_contracts`
- **AC-23.6 [API] (P)** `live_value` sums only `SIGNED`/`ACTIVE`, non-expired contracts, one entry per currency, largest first; contracts without a value **or without a currency** (PO, 5 Dec 2026) are counted in `live_without_value`, not summed. – `test_ac_23_6_live_value_per_currency_signed_active_not_expired`
- **AC-23.7 [API] (P)** `active_contracts` excludes expired and terminated contracts. – `test_ac_23_7_active_contracts_excludes_expired_and_terminated`
- **AC-23.8 [API] (P)** `notice_90_days` = visible contracts in bucket `DUE_SOON` or `AT_RISK` (boundaries −3, 0, 30, 31, 90 in; 91 and expired out). – `test_ac_23_8_notice_90_days_is_due_soon_plus_at_risk`
- **AC-23.9 [API] (P)** `open_review_cycles` counts visible contracts with a cycle in `OPEN` or `IN_REVIEW`. – `test_ac_23_9_open_review_cycles_counts_contracts_with_open_or_in_review_cycle`
- **AC-23.10 [API] (P)** `needs_action` has at most 8 items, each contract once with its most urgent reason, ordered `AT_RISK` (fewest days to notice first, so passed notices lead) → `AWAITING_ME` → `DUE_SOON`; `needs_action_total` gives the full count. – `test_ac_23_10_needs_action_order_reason_and_limit`
- **AC-23.11 [API] (S)** Calling the endpoint creates no audit event and changes no data. – `test_ac_23_11_creates_no_audit_event_and_changes_no_data`
- **AC-23.12 [UI] (P)** Clicking At risk / Awaiting me opens the Workspace with that bucket active; Live value / Active / In review open the Workspace with the matching status filter; "View all" opens it sorted by notice deadline; a Needs action row opens `/contracts/:id`; the **Notice ≤ 90 days card is not a button** and has no click action (PO amendment, 5 Dec 2026). – `it("AC-23.12 …")` ×4
- **AC-23.13 [UI] (P)** Live value shows one line per currency; no combined total is shown. – `it("AC-23.13 …")`
- **AC-23.14 [API/UI] (E)** With no visible contracts the API returns zeros and empty lists, and the page shows "No contracts visible to you yet" with zeros, not an error. – `test_ac_23_14_no_visible_contracts_returns_zeros`, `it("AC-23.14 …")`
- **AC-23.15 [UI] (E)** On API error the page shows "Overview unavailable – Retry" and Retry refetches. – `it("AC-23.15 …")`
- **AC-23.16 [UI] (NF)** Works at 375 / 768 / 1024 / 1440 / 1536 px (KPI grid 1/2/3/3/6 columns; titles do not truncate; Needs action rows stack below 768 px), keyboard-only (cards and row links are buttons with visible focus), dark mode via tokens, 4.5:1 contrast, `prefers-reduced-motion`. – manual check (see 09-Test-Evidence)


## US-24 Operational hardening (CC-14, ADR-0020)

Audit Phase 1 (5 Dec 2026). No change to existing response shapes, `visibility_predicate`, audit or concurrency rules; no migration. Backend tests: `test_hardening_config.py`, `test_observability.py`, `test_rate_limits.py`, `test_daily_job.py`, `test_security_headers.py`.

- **AC-24.1 [API] (S)** The app refuses to start when `JWT_SECRET_KEY` is under 32 characters or any secret still holds an example placeholder (`replace-with…`, `change_me…`); the error names the setting, never its value. – `test_ac_24_1_*` (5)
- **AC-24.2 [API] (S)** CORS allows exactly the origins in `CORS_ORIGINS` (comma-separated; default the two local Vite origins); any other origin gets no `Access-Control-Allow-Origin`. – `test_ac_24_2_*` (3)
- **AC-24.3 [API] (S)** With `APP_ENV=production` a `*` origin is refused at startup; outside production it is allowed. – `test_ac_24_3_*` (2)
- **AC-24.4 [API] (P)** Every response, including errors, has `X-Request-ID`; a valid incoming id (8–64 of `A-Za-z0-9._-`) is echoed, anything else is replaced by a generated one. – `test_ac_24_4_*` (4)
- **AC-24.5 [API] (E)** An unhandled error returns the unchanged `500 INTERNAL_ERROR` envelope with `X-Request-ID` and logs one ERROR record with that id and the stack trace; `LOG_FORMAT=json` writes one JSON object per line. – `test_ac_24_5_*` (2)
- **AC-24.6 [API] (P)** `GET /health/ready` (no session) returns `200 {"status":"ready"}` when the database answers `SELECT 1` within 2 s. – `test_ac_24_6_ready_when_database_answers`
- **AC-24.7 [API] (E)** `GET /health/ready` returns `503 {"status":"unavailable"}` when it does not. – `test_ac_24_7_unavailable_when_database_does_not_answer`
- **AC-24.8 [API] (S)** The 6th sign-in attempt within a minute for one email returns `429 RATE_LIMITED` with `Retry-After`, even with the right password. – `test_ac_24_8_*` (2)
- **AC-24.9 [API] (S)** The 6th attempt within a minute from one client IP returns 429, across different emails. – `test_ac_24_9_sixth_login_from_one_ip_is_limited_across_emails`
- **AC-24.10 [API] (P)** Once the minute has passed, sign-in works again. – `test_ac_24_10_*` (2)
- **AC-24.11 [API] (S)** A failed sign-in writes a WARNING to the `app.security` log with email and client IP, never the password; an unknown email still runs one bcrypt check (dummy hash), so timing does not reveal accounts. – `test_ac_24_11_*` (2)
- **AC-24.12 [API] (S)** The 11th request in a minute from one user to `POST /assistant/turn` or `POST /rag/query` (one shared budget) returns 429; other users are not affected. – `test_ac_24_12_*` (2)
- **AC-24.13 [API] (S)** The 201st LLM request in a business day from one user returns 429 with `Retry-After` until business midnight; the cap resets the next day. – `test_ac_24_13_daily_llm_cap_resets_next_business_day`
- **AC-24.14 [API] (P)** The daily job creates the same reminders as `POST /notifications/run-reminders` and audits `REMINDERS_RUN` as the active Procurement/Admin user in `SCHEDULER_ACTOR_EMAIL`; any other value stops the job with a config error. – `test_ac_24_14_*` (2)
- **AC-24.15 [API] (E)** A second run on the same day creates no duplicate reminders or emails. – `test_ac_24_15_second_run_same_day_creates_no_duplicates`
- **AC-24.16 [API] (P)** The daily job deletes expired idempotency keys and keeps live ones. – `test_ac_24_16_expired_idempotency_keys_are_purged`
- **AC-24.17 [API] (E)** When another runner holds the advisory lock, the job does nothing and logs that it skipped; a missed run is caught up on start; a failed run is logged and the scheduler continues. – `test_ac_24_17_*`, `test_should_catch_up_*`, `test_scheduler_logs_a_failed_run_and_keeps_going`
- **AC-24.18 [API] (S)** API responses carry `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`; `/docs` and `/redoc` get the same headers without the CSP. – `test_ac_24_18_*` (2)
- **AC-24.19 [API] (S)** `Strict-Transport-Security` is sent only with `APP_ENV=production`. – `test_ac_24_19_*` (2)
- **AC-24.20 [API] (S)** RAG keyword tokens never contain `LIKE` wildcards (`%`, `_`), and each token is passed through `escape_like`. – `test_ac_24_20_keyword_tokens_never_carry_like_wildcards`

CC-15 (5 Dec 2026) adds two criteria to this story. Backend tests: `test_schema_indexes.py`, `test_openapi_errors.py`.

- **AC-24.21 [DB] (NF)** After `alembic upgrade head`, `ix_contracts_supplier_id` (`supplier_id`) and `ix_audit_events_entity` (`entity_type, entity_id, occurred_at DESC`) exist in schema `northstar`, and the models declare both; one step down removes them. – `test_ac_24_21_*` (3)
- **AC-24.22 [API] (P)** The generated OpenAPI document declares the error envelope `ErrorResponse` on each operation for the statuses it can return: 401/403 when signed in, 404 with path parameters, 409/428 with `If-Match`, 422 with input, 429 on login and the LLM endpoints; reads declare no 428. Response bodies are unchanged. – `test_ac_24_22_*` (5)

## US-25 My reviews queue (CC-18)

- **AC-25.1 [UI/API] (P/S)** My reviews opens the signed-in user's `AWAITING_ME` contracts only; the server's existing visibility predicate remains in force. Opening a contract and returning brings the user back to My reviews.
- **AC-25.2 [UI] (NF)** Overview KPI titles remain fully visible at 1280 px and 1440 px; titles wrap when needed instead of being clipped.
- **AC-25.3 [UI] (NF)** The supplier register shows operational columns without horizontal scrolling at a 1280 px viewport. At narrow widths, horizontal scrolling stays within the table region and does not widen the page.
