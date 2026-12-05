# Screen Designs – Northstar Contract Workspace MVP1

Current, built screens. Seed data, today = 28 Nov 2026, signed in as **Meera Iyer (Procurement)** unless stated.
Visual rules: [design-system/northstar/MASTER.md](../design-system/northstar/MASTER.md) and the page rules in
[design-system/northstar/pages/](../design-system/northstar/pages/) (page rules override MASTER).

The pre-build mockups approved on 28 Nov 2026 are kept as design history in
[archive/mockups-2026-11-28/](archive/mockups-2026-11-28/).

## Screenshots – to capture

Screenshots could not be captured automatically during CC-02: every shot needs a signed-in session and UI
interaction, which needs a browser-automation dependency (not added without approval). **A teammate captures them**
with this checklist and saves each PNG under `docs/img/screens/` with the file name given; then replace this
checklist line with `![…](img/screens/<file>)` in the matching section below.

Setup: fresh seed (`backend/seed.py`), `VISIBILITY_MODE=SCOPED`, browser window **1440 px** wide, sign in as Meera
unless stated.

- [ ] `01-sign-in.png` – Sign-in page (empty form).
- [ ] `02-workspace.png` – Workspace default: tiles Due soon 3 · Awaiting me 2 · At risk 1, C1 selected.
- [ ] `03-filter-search.png` – At risk tile active + search `orbit` → only NS-2026-0002.
- [ ] `04-detail-actions.png` – Detail of an incomplete contract (create one through step 1 only) showing **Edit**, **Upload new version**, **Continue setup**, **View source**, greyed-out Review contract, "Setup incomplete" badge.
- [ ] `05-view-source.png` – View source on C1 v3 with the version list; second shot optional with v1 and the "Superseded" banner.
- [ ] `06-edit-approved.png` – Edit dialog on C5 (ACTIVE): dates, value and currency locked with "Approved – change through an amendment".
- [ ] `07-upload-reset-warning.png` – Upload new version on C1 after choosing a PDF: warning "Uploading a new draft resets 1 completed review to Pending."
- [ ] `08-manage-approvers-locked.png` – Manage approvers on C1: Meera's DONE row locked "Decision recorded – cannot be removed".
- [ ] `09-wizard-duplicate.png` – Contract Creation step 1 with supplier Apex IT Services and type SERVICES: duplicate banner listing NS-2026-0001 and the "This is not a duplicate" checkbox.
- [ ] `10-erp-lookup.png` – Register new supplier → Look up in ERP (simulated), search `apex`: Apex shown as "Already registered as SUP-0001", another record selectable.
- [ ] `11-erp-outage.png` (optional) – same with `ERP_MOCK_FAIL=true`: error and **Retry**.
- [ ] `12-suppliers-unverified.png` – Suppliers table with one supplier created without ERP reference, showing **Unverified**.
- [ ] `13-users.png` – Users screen, signed in as **Admin**.
- [ ] `14-notifications.png` – bell panel open as **Tom** after Admin ran reminders (30-day reminder for NS-2026-0002).
- [ ] `15-email-log.png` – Simulated Email Log as **Admin** with the Run reminders summary shown.
- [ ] `16-review-panel.png` – Review contract modal open on a pending contract approval or renewal review showing version + View source, Approve, and Return.
- [ ] `17-renewal-section.png` – C8 (`NS-2026-0008`) detail showing Renewal section progress, decision, and On time notice badge.
- [ ] `18-overview.png` – Portfolio overview (`/overview`) as Meera: six KPI cards and Needs action table; second shot at 375 px with stacked rows; optional third as Admin (C7 counted).

## Screens

| # | Screen | Purpose | Stories | Key ACs | Page rules |
|---|---|---|---|---|---|
| S1 | Sign in | Seeded-user login, inline email check, error message | US-1 | AC-1.1, AC-1.7 | [login.md](../design-system/northstar/pages/login.md) |
| S2 | Workspace – default | Tiles, list sorted by notice deadline, detail, approvals, activity | US-2, US-3, US-5 | AC-2.1, AC-3.1, AC-5.1 | [workspace.md](../design-system/northstar/pages/workspace.md) |
| S3 | Workspace – filter + search | Tile filter combined with search | US-2, US-4 | AC-2.3, AC-4.7 | workspace.md |
| S4 | Contract detail actions | Edit, Upload new version, Continue setup, View source, legacy SharePoint link | US-5, US-8, US-9 | AC-8.31, AC-8.43, AC-8.58, AC-9.17 | workspace.md, [dialogs.md](../design-system/northstar/pages/dialogs.md) |
| S5 | View source | Inline viewer, version history, Superseded banner, Download | US-6 | AC-6.1–6.3 | workspace.md |
| S6 | Edit contract dialog | Changed-fields-only edit; locked fields after approval; Admin-only untick of Confidential; reset confirm; stale reload | US-8 | AC-8.43–8.49 | dialogs.md |
| S7 | Upload new version dialog | Draft upload with reset warning and file checks | US-9 | AC-9.17–9.20 | dialogs.md |
| S8 | Assign reviewers dialog (`AssignStepsModal`) | Assign sequential steps (`#1`, `#2`, …) with required role indicators & suggested due dates; owner excluded | US-16 | AC-10.29–10.31, AC-16.1 | [review-cycle.md](../design-system/northstar/pages/review-cycle.md) |
| S9 | Contract Creation wizard | 3 steps, Back, resume, duplicate banner, category, legacy link, Confidential | US-8 | AC-8.28–8.30, AC-8.33, AC-8.58–8.64 | [contract-creation.md](../design-system/northstar/pages/contract-creation.md) |
| S10 | Supplier register + ERP lookup | Simulated ERP lookup, outage + Retry, manual entry | US-7 | AC-7.29, AC-7.30 | [suppliers.md](../design-system/northstar/pages/suppliers.md) |
| S11 | Suppliers | Directory with Unverified badge, activate/deactivate | US-7 | AC-7.31 | suppliers.md |
| S12 | Users (Admin) | User search, filters, create/edit, activate/deactivate | US-11 | AC-11.1 | [users.md](../design-system/northstar/pages/users.md) |
| S13 | Notifications panel (header bell) | Unread badge, newest 20 notifications, open contract, Mark as read / Mark all as read | US-12 | AC-12.7 | workspace.md |
| S14 | Simulated Email Log | Paged table of simulated emails (own; Admin all visible); Run reminders for Procurement/Admin | US-12 | AC-12.8 | [email-log.md](../design-system/northstar/pages/email-log.md) |
| S15 | Unified Review Cycle panel | Purpose/round/status badges, disabled Submit gate with blocking reasons, sequential step progress, Delegation, Resubmit, Renewal outcome & notice proof, Round history | US-16 | AC-16.1, AC-16.33–16.35, AC-16.41–16.44 | [review-cycle.md](../design-system/northstar/pages/review-cycle.md) |
| S16 | Reviewer screen (`ReviewPanelModal`) | Document link, What changed diff vs baseline, Key terms card (`uplift`, `auto_renewal`), role checklist, Approve / Return / 2-step Reject, current-round `Recorded:` state, Admin read-only | US-16 | AC-16.5, AC-16.36–16.40 | [review-cycle.md](../design-system/northstar/pages/review-cycle.md) |
| S17 | Portfolio overview (`/overview`, CC-12) | Where the visible portfolio stands: 6 KPI cards (Live value per currency, Active, Notice ≤ 90 days, At risk, Awaiting me, In review) + top-8 Needs action; every clickable figure opens the Workspace list or contract page | US-23 | AC-23.1, AC-23.12–23.16 | [overview.md](../design-system/northstar/pages/overview.md) |
| S18 | Northstar Assistant panel (CC-11, CC-13) | Floating panel with scope chip; suggested prompts follow the contract scope; contract card shows supplier, status, notice deadline, days to notice | US-22 | AC-22.1, AC-22.15–22.19 | [ask.md](../design-system/northstar/pages/ask.md) |

### S2 · Workspace – layout

- **Top:** three status tiles (Due soon, Awaiting me, At risk); each is a filter; one active at a time.
- **Left:** contract list with bucket, Confidential and Setup incomplete badges and days to notice.
- **Centre:** owner, status, notice deadline, expiry, next action; actions **Edit**, **Upload new version** (plus signed-copy activation checkbox on `APPROVED`),
  **Continue setup** (Procurement/Admin), **View source**, **Review contract** (active when the user holds the active sequential step); the legacy
  SharePoint link as a small "reference only" note.
- **Right:** Unified **Review cycle** panel (`ReviewCyclePanel` — S15) and **Recent activity**.
- **Sidebar:** Overview (CC-12, first item), Workspace, Ask Northstar, Contract Creation (Procurement/Admin), Suppliers, Documents, Email log, Users (Admin only).
- **Header (right):** notification bell (S13) then the profile button.

### S17 · Portfolio overview (CC-12)

- **Header:** `h1` "Portfolio overview" with Lucide `Gauge`; "As of <business date> · contracts visible to you".
- **KPI row:** 1 column @375, 2 @768, 3 @1024, 6 @≥1280 (so 6 at 1440). Live value lists one line per currency (largest
  first) plus "+ n without value"; never a combined total. **Notice ≤ 90 days is display-only** (plain card, no button)
  because no Workspace filter matches that exact set (PO amendment, 5 Dec 2026).
- **Click targets:** Live value → Workspace `status = ACTIVE, SIGNED`; Active → `status = ACTIVE`; At risk /
  Awaiting me → that tile bucket active; In review → `status = IN_REVIEW`; "View all" → sorted by notice
  deadline ascending; Needs action row → `/contracts/:id`.
- **Needs action:** up to 8 rows (Contract ref + title, Supplier, Owner, Notice deadline, Days left, Reason chip);
  header shows "n of total". Below 768 px each row stacks with inline labels.
- **States:** skeleton cards while loading; "Overview unavailable – Retry" alert on error; "No contracts visible to you
  yet" with zeros when every figure is zero; "Nothing needs action right now." for an empty table.

### S13–S14 · Notifications and Simulated Email Log (CC-03)

The bell (`components/layout/NotificationBell.tsx`) is a 36 px square button matching the profile button, with a
destructive-token badge (9+ cap) and the accessible name "Notifications, N unread". Its panel is a non-modal
`role="dialog"` (Escape / outside click close, focus returns to the bell): event icon + label chip, title (bold when
unread), two-line body, time, contract reference link, per-row **Mark as read**, header **Mark all as read**
(disabled when nothing is unread), footer **View email log**. It polls every 60 s. The Email Log page
(`pages/EmailLogPage.tsx`) follows the Users table pattern. Flow [F12](06-Flows.md#f12-notifications-reminders-and-escalation-cc-03).

### S6–S8 · Maintenance dialogs

All three use the shared `ModalShell` (focus trap, Escape, focus return). Titles follow `<Action> · <contract ref>`.
Role-gated buttons are hidden for other roles; Upload new version and Manage approvers are hidden on
SIGNED/ACTIVE/TERMINATED contracts. Details in [dialogs.md](../design-system/northstar/pages/dialogs.md) and flow
[F7](06-Flows.md#f7-edit-contract--review-reset-and-amendment_required).

### S9 · Contract Creation wizard

Contract Details → Initial Document → Assign Approvers. Back from step 2 to 1 (new contract) and 3 to 2. Resume opens
at the missing step. Duplicate banner on step 1. Flows [F8](06-Flows.md#f8-resume-an-unfinished-contract-and-back),
[F9](06-Flows.md#f9-duplicate-check-visibility-safe).

### S10–S11 · Suppliers and ERP lookup

"Look up in ERP (simulated)" at the top of the register dialog; already registered records disabled; outage shows
Retry and manual entry stays possible; manual suppliers show **Unverified**. Flow
[F10](06-Flows.md#f10-erp-supplier-lookup-incl-outage).

## UI decisions

1. Tiles use the notice deadline, not the expiry date (BR-3/BR-4; open question OD-7).
2. Due soon (31–90 days) and At risk (≤ 30 days or passed) are separate; Awaiting me can overlap either.
3. Review contract opens `ReviewPanelModal` (S16) when the user owns the active sequential step; Admin sees read-only oversight (`ADMIN_CANNOT_APPROVE`).
4. `VISIBILITY_MODE=SCOPED` by default; confidential contracts restricted ([ADR-0001](adr/0001-visibility-scoped-and-confidential.md)).
5. PDFs preview inline (iframe); DOCX previews inline via `mammoth` + sanitization; both have **Download**.
6. Role-gated controls are hidden for roles that can never use them; state-based limits are disabled with a reason.
7. Every mandatory field shows an inline error on blur and submit (`validateRequiredField`, `getFieldInputClass`,
   `FieldError`, `aria-invalid`, `role="alert"`); new mandatory fields follow the same pattern.


---

## CC-08 Documents UI (`/documents`, Contract Documents tab, Supplier 360 Documents tab)

- **Documents page (`/documents`)**: Sidebar item for all roles; tabs **All documents** (owner/type/expiry/archived filters + paginated table) and **Library** (grouped by type; Procurement/Admin write actions). Search box toggles between **Titles** and **Inside documents** (D-9 snippets with page/section and viewer link).
- **Contract page → Documents tab**: Split into **Agreement** (existing versions + extraction status badge) and **Attachments** (`ManagedDocumentsTable` with Add attachment, New version, Archive, Details drawer, and `DocumentViewer`).
- **Supplier 360 → Documents tab**: Compliance table with expiry column, `ComplianceStatusChip` (`Valid`, `Expires in n days`, `Expired`), header `"Compliance expired"` badge, and `"Add document"` for Procurement/Admin.
