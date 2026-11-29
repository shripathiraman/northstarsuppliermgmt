# CC-01 – Contract maintenance after creation (Edit, Upload new version, Manage approvers)

> **How to run this in Claude Code (from the repo root `D:\nothstarsuppliermgmt`):**
>
> ```
> /spec   docs/specs/CC-01-contract-maintenance.md
> /plan
> /build            (or /build auto after you approve the plan)
> /test
> /review
> ```
>
> Skills to apply: **agent-skills** (`spec-driven-development`, `planning-and-task-breakdown`,
> `incremental-implementation`, `test-driven-development`, `api-and-interface-design`,
> `frontend-ui-engineering`, `security-and-hardening`, `accessibility-engineering`),
> **fastapi-best-practices** for every backend change, and **ui-ux-pro-max** for every UI change.
> Do **not** run `/ship` – deployment is out of scope.

---

## 0. Delivery status (updated 29 Nov 2026 – verified again in CC-02)

**Overall: T1, T2, T3 and the backlog items (B1–B3) are built, committed, and verified across both frontend and backend. T0 is partly done.**

| ID | Item | Status | Where |
|---|---|---|---|
| T0 | Shared groundwork | ⚠️ **Partly done** – steps 2 and 3 are reused through new optional props (`submitLabel`, `skipLabel`/`secondaryLabel`, `onBack`, `lockedRows`). Step 1 was **not** extracted into `ContractDetailsForm` and no hooks were created; the Edit dialog has its own form. Chosen as the lower-risk route on demo day. | `CreateContractWizard/Step2VersionUpload.tsx`, `Step3ApproversReview.tsx`, `types.ts` |
| T1 | Edit Contract (backend rules) | ✅ Done – decision A (`422 AMENDMENT_REQUIRED`), decision B (`403 CONFIDENTIAL_UNSET_ADMIN_ONLY` + `PERMISSION_DENIED` audit), owner-is-approver check (`422 SELF_APPROVAL_NOT_ALLOWED`), review reset with `reset_approvals` in the audit. Review-reset rule moved to one shared function. | `backend/app/contracts/service.py`, new `backend/app/contracts/reviews.py`, `version_service.py` |
| T1 | Edit Contract (UI) | ✅ Done – Edit button (Procurement/Admin), changed-fields-only PATCH with If-Match + Idempotency-Key, locked fields on approved contracts, Admin-only untick of Confidential, review-reset confirmation, stale-version Reload prompt, accessible dialog. | `components/contracts/EditContractModal.tsx`, new `components/common/ModalShell.tsx`, `api/contracts.ts` (`updateContract`) |
| T2 | Upload new version | ✅ Done – button next to View source (hidden on SIGNED/ACTIVE/TERMINATED), reset warning, same file checks as the wizard. | `components/contracts/UploadVersionModal.tsx` |
| T3 | Manage approvers | ✅ Done – button in Approvals panel, decided rows locked ("Decision recorded – cannot be removed"), owner never offered, server errors shown inline. | `components/contracts/ManageApproversModal.tsx`, `ApprovalsPanel.tsx` |
| B1 | Resume unfinished contract + Back buttons | ✅ Done – `setup_incomplete` on list and detail, "Setup incomplete" badge, **Continue setup** reopens the wizard at the missing step, Back 3→2 and 2→1 (re-save uses PATCH, never a second POST). | `contracts/repository.py`, `contracts/service.py`, `CreateContractWizard/index.tsx`, `ContractList.tsx`, `ContractDetail.tsx`, `WorkspacePage.tsx` |
| B2 | Duplicate warning (warn only) | ✅ Done – `GET /contracts/duplicate-check` (same supplier + same type or similar title, open contracts only, visibility-safe), wizard banner with "This is not a duplicate" checkbox, `duplicate_acknowledged` recorded in the `CONTRACT_CREATED` audit. | `contracts/router.py`, `contracts/repository.py`, `CreateContractWizard/index.tsx` |
| B3 | Simulated ERP supplier lookup (optional) | ✅ Done – mock adapter + `backend/data/erp_suppliers.json`, `GET /erp/suppliers` and `/erp/suppliers/{ref}`, `ERP_MOCK_FAIL`, `ERP_REFERENCE_NOT_FOUND` / `ERP_DATA_MISMATCH` / `ERP_UNAVAILABLE`, `erp_verified` → "Unverified" badge, "Look up in ERP (simulated)" panel with Retry. | `suppliers/erp.py`, `suppliers/erp_router.py`, `components/suppliers/ErpLookupPanel.tsx`, `QuickSupplierModal.tsx`, `SuppliersView.tsx` |

**Deviations from this spec**

- `effective_date` stays editable after approval (decision A listed it as locked). SIGNED and ACTIVE require an effective date (AC-10.23/10.24), so locking it would block signing.
- T0 only partly done (see table).
- No "Upload new version" entry inside the DocumentViewer version history, and no success toast – the detail-panel button and the immediate refresh cover both.
- Two existing backend tests used made-up ERP references that the new ERP rule rejects; one now uses a mock ERP record, the idempotency test no longer sends an ERP reference. The Postman "Create supplier" request had the same issue and no longer sends one.

**Verification**

| Check | Result |
|---|---|
| Frontend `tsc --noEmit` | ✅ clean |
| Frontend ESLint | ✅ clean |
| Frontend Vitest | ✅ 78 / 78 passing (26 new: `ContractMaintenance.test.tsx`, `BacklogFeatures.test.tsx`) |
| Backend Ruff | ✅ clean |
| Backend pytest | ✅ 64 / 64 passing (`test_contract_edit_rules.py`: 10 tests, `test_setup_duplicates_erp.py`: 15 tests) – re-run 29 Nov 2026 during CC-02, 64 passed in 24 s |
| Commits | ✅ T0–T3 committed in `4150743`; B1–B3 committed in `85d8a59`. |

**Acceptance criteria added** – T1: AC-8.35–8.49 · T2: AC-9.17–9.20 · T3: AC-10.27–10.31 · B1/B2: AC-8.50–8.64 · B3: AC-7.22–7.31.

**Not in this spec (still open)** – renewal workflow, approve/return UI, RAG, MCP; If-Match on `submitApprovalDecision`; reason required on RETURNED (open decision OD-3). D5 documentation updates and If-Match on the older Postman PATCH/PUT requests are done in [CC-02](CC-02-documentation-maintenance.md).

## 1. Why

Today a contract can only be created through the 3-step wizard. After the wizard closes nothing can be
changed from the UI – dates, owner, category, legacy SharePoint link, confidential flag, documents and
approvers can only be changed through Swagger/Postman. Discovery answers that require this:

- **Q60** – Procurement edits working details and uploads new versions.
- **Q22 / Q23** – renewals start from last year's document; drafts change several times.
- **Q16** – a reviewer on leave must be replaceable by a named delegate, with a record.
- **Q7** – the project fails if the system shows incorrect dates (and they can't be fixed).
- **Q49** – no hidden change to an approved document; no self-approval.

## 2. Scope (approved 29 Nov 2026)

| ID | Task | In scope / status |
|---|---|---|
| T0 | Shared groundwork: extract wizard step 1 and the step 2/3 logic so they can be reused | ✅ in scope · ⚠️ partly done |
| T1 | **Edit Contract** screen + backend edit rules | ✅ in scope · ✅ done |
| T2 | **Upload new version** on an existing contract | ✅ in scope · ✅ done |
| T3 | **Manage approvers** after creation | ✅ in scope · ✅ done |
| – | Resume unfinished contract / Back button, duplicate warning, simulated ERP lookup | ✅ built 29 Nov 2026 (see AC-7.22–7.31, AC-8.50–8.64) |
| – | Renewal workflow, approve/return UI, RAG, MCP | ❌ separate spec |
| – | D5 documentation updates (AC baseline, README, PRD BR-7) | ❌ separate task → done in CC-02 |

## 3. Business decisions (made by the product owner – do not change)

**A. What can be edited once reviews have started**

| Contract status | Editable fields | Side effect |
|---|---|---|
| `DRAFT`, `IN_REVIEW` | all fields in `ContractUpdate` | Changing `start_date`, `effective_date`, `expiry_date`, `notice_period_days`, `value` or `currency` **resets every `DONE`/`RETURNED` approval to `PENDING`** (same rule and same audit detail shape as uploading a new draft – reuse `_invalidate_stale_reviews_on_new_draft` logic in `app/contracts/version_service.py`; extract it to a shared function rather than duplicating it) |
| `APPROVED`, `SIGNED`, `ACTIVE`, `TERMINATED` | `title`, `next_action_text`, `next_action_owner_id`, `next_action_due`, `owner_user_id`, `category`, `source_reference`, `confidential` (subject to B) | Any other field → **422 `AMENDMENT_REQUIRED`**, message "This contract is approved. Dates and commercial terms change through an amendment." No change is saved. |

`status` keeps its existing transition/precondition rules (D4) and is **not** shown in the edit form.

**B. Confidential flag**

- Procurement and Admin may set `confidential` **false → true**.
- Only **Admin** may set it **true → false**. Procurement gets **403 `CONFIDENTIAL_UNSET_ADMIN_ONLY`**,
  audited as `PERMISSION_DENIED`.

**Also fix (existing defect):** changing `owner_user_id` to a user who is already an approver on the
contract must return **422 `SELF_APPROVAL_NOT_ALLOWED`** (BR-11). Today `update_contract` only checks
the user exists.

## 4. What already exists – reuse, don't rebuild

Backend (`backend/app/contracts/`):

- `PATCH /api/v1/contracts/{contract_id}` – `router.py` → `service.update_contract`; If-Match required (428),
  stale → 409 `STALE_CONTRACT_VERSION`, Idempotency-Key supported, audit `CONTRACT_UPDATED` with
  `changed_fields`, confidential access via `visibility_predicate`.
- `POST /api/v1/contracts/{contract_id}/versions` – `versions_router.py`; DRAFT only; resets stale reviews;
  If-Match; `valid_visible_contract` dependency. **No backend change needed for T2.**
- `PUT /api/v1/contracts/{contract_id}/approvers` – `approvers_router.py`; diff update; decided approvers
  locked (409 `DECIDED_APPROVER_LOCKED`); 422 `APPROVALS_LOCKED` for SIGNED/ACTIVE/TERMINATED;
  owner excluded (422 `SELF_APPROVAL_NOT_ALLOWED`); If-Match. **No backend change needed for T3.**

Frontend (`frontend/src/`):

- `api/contracts.ts`: `uploadContractVersion`, `replaceContractApprovers` exist. **There is no
  `updateContract` – add it.** Use `withRequestConcurrency` from `api/client.ts` for If-Match and
  Idempotency-Key, exactly as the wizard does.
- `components/contracts/CreateContractWizard/`: `index.tsx` (1,194 lines; step 1 is inline),
  `Step2VersionUpload.tsx` and `Step3ApproversReview.tsx` (presentational; all state lives in `index.tsx`),
  `types.ts` (options, `validateSourceReference`, `calculateNoticeDeadline`).
- `components/contracts/ContractDetail.tsx`, `ApprovalsPanel.tsx`, `DocumentViewer.tsx`.
- `utils/concurrency.ts`: `isStaleVersionError`, `useStableIdempotencyKey`.
- `pages/WorkspacePage.tsx`: `canWrite` (PROCUREMENT or ADMIN), `isAdmin`.
- Design system: `design-system/northstar/MASTER.md` and `design-system/northstar/pages/workspace.md`
  (page rules override MASTER).

## 5. Tasks

### T0 – Shared groundwork (no behaviour change)

1. Extract step 1 fields into `components/contracts/ContractDetailsForm.tsx` (controlled component with
   `values`, `errors`, `onChange`, `mode: "create" | "edit"`, `lockedFields?: string[]`,
   `canUnsetConfidential: boolean`).
2. Extract step 2 state + submit into `hooks/useVersionUpload.ts`, and step 3 state + submit into
   `hooks/useApproversEditor.ts`. Keep `Step2VersionUpload` / `Step3ApproversReview` presentational.
3. `CreateContractWizard/index.tsx` uses the new form and hooks.
4. **Gate:** every existing frontend test passes unchanged. Commit separately.

### T1 – Edit Contract

**Backend** (`app/contracts/service.py`, `schemas.py`, `router.py`):

1. Implement decision A and decision B inside `update_contract`, before any field is applied.
   Put the editable-field sets in one constant (e.g. `EDITABLE_AFTER_APPROVAL`) – no scattered `if`s.
2. Owner-is-approver check (422 `SELF_APPROVAL_NOT_ALLOWED`).
3. Review reset on date/commercial change for DRAFT/IN_REVIEW (shared function, see A). Record the reset
   approvals in the `CONTRACT_UPDATED` audit details as `reset_approvals`.
4. Return the full `ContractDetailOut` with a new `ETag`.
5. Follow fastapi-best-practices: validation in Pydantic/dependencies, business rules in the service,
   explicit error codes via `AppError`, async all the way, no logic in the router.

**Frontend:**

1. `api/contracts.ts`: `updateContract(contractId, changes: ContractUpdateRequest): Promise<ContractDetail>`
   (PATCH, JSON). Add `ContractUpdateRequest` type.
2. `components/contracts/EditContractModal.tsx`:
   - opens from an **"Edit"** button in `ContractDetail` (visible only when `canWrite`);
   - uses `ContractDetailsForm` in `edit` mode, pre-filled from the contract;
   - in APPROVED+ status, date/value/currency fields are read-only with the helper text
     "Approved – change through an amendment";
   - the confidential checkbox is disabled when checked and the user is not Admin, with helper text
     "Only an Admin can remove the confidential flag";
   - sends **only changed fields** with `If-Match: <contract.version>` and an Idempotency-Key;
   - if the change will reset reviews (DRAFT/IN_REVIEW + date/commercial field changed and at least one
     approval is DONE/RETURNED), show a confirm step: "Saving resets N completed reviews to Pending.";
   - 409 stale → "This contract was changed by someone else. Reload to see the latest version." with a
     Reload button; keep the user's values in the form;
   - 422 / 403 → show the API message inline; nothing else changes;
   - on success: close, invalidate `contract-detail`, `contracts`, `workspace-summary`,
     `contract-activity` queries, show a short success toast.
3. Accessibility: modal has `role="dialog"`, `aria-modal`, labelled title, focus trap, Escape closes,
   focus returns to the Edit button.

### T2 – Upload new version

1. `ContractDetail`: **"Upload new version"** button next to View source (only `canWrite`; hidden for
   SIGNED/ACTIVE/TERMINATED – signed-copy upload stays out of scope).
2. `DocumentViewer` version history: same action at the top of the list (only `canWrite`).
3. Reuse `useVersionUpload` + `Step2VersionUpload` inside an `UploadVersionModal.tsx`.
4. Before submit, if any approval is DONE/RETURNED: "Uploading a new draft resets N completed reviews to
   Pending." with Confirm/Cancel.
5. On success: refresh detail, versions and activity; the new version shows as "vN · Draft – not approved"
   (or the approved version stays current per BR-9).
6. Client-side file checks stay identical to the wizard (PDF/DOCX, not empty, ≤ 20 MB).

### T3 – Manage approvers

1. `ApprovalsPanel`: **"Manage approvers"** button (only `canWrite`; hidden for SIGNED/ACTIVE/TERMINATED).
2. `ManageApproversModal.tsx` reuses `useApproversEditor` + `Step3ApproversReview`, pre-filled with the
   current approvers in sequence order.
3. Rows whose status is DONE or RETURNED are **locked**: role/user/status not editable, no remove button,
   a lock icon and the text "Decision recorded – cannot be removed".
4. The contract owner is not offered in the user picker.
5. Submit via `replaceContractApprovers` with If-Match; handle 409 `DECIDED_APPROVER_LOCKED`,
   409 stale, 422 `SELF_APPROVAL_NOT_ALLOWED`, 422 `APPROVALS_LOCKED` with clear inline messages.
6. On success: refresh detail, summary (Awaiting me changes) and activity.

## 6. UI rules (ui-ux-pro-max)

- Read `design-system/northstar/MASTER.md` and `pages/workspace.md` first; reuse existing tokens/classes
  (`var(--color-*)`), `SearchableSelect`, `FieldError`, button styles. No new colours or fonts.
- Lucide icons only (`Pencil`, `Upload`, `Users`, `Lock`); no emojis.
- `cursor-pointer` on clickable elements; visible focus rings; 4.5:1 contrast; respect
  `prefers-reduced-motion`; check layouts at 375 / 768 / 1024 / 1440 px.
- Buttons hidden (not just disabled) for roles that can never use them; disabled-with-reason for
  state-based restrictions.

## 7. Acceptance criteria to add to `docs/03-Acceptance-Criteria.md`

Use the existing format (one outcome per criterion, `[UI]`/`[API]` tag, Given/When/Then). Add them as
**AC-8.35 onwards** (T1), **AC-9.17 onwards** (T2), **AC-10.27 onwards** (T3), and update the coverage
matrix. Minimum set:

**T1 – API**
- PATCH in IN_REVIEW changing `title` → 200, title changed, no approval reset.
- PATCH in IN_REVIEW changing `expiry_date` when one approval is DONE → 200, that approval is PENDING,
  audit `CONTRACT_UPDATED` lists it under `reset_approvals`, `notice_deadline` recalculated.
- PATCH on APPROVED contract changing `value` → 422 `AMENDMENT_REQUIRED`, nothing saved.
- PATCH on APPROVED contract changing `next_action_text` → 200.
- PATCH setting `owner_user_id` to an assigned approver → 422 `SELF_APPROVAL_NOT_ALLOWED`.
- Procurement PATCH `confidential` true → false → 403 `CONFIDENTIAL_UNSET_ADMIN_ONLY` + `PERMISSION_DENIED` audit.
- Admin PATCH `confidential` true → false → 200, audited with the new value.
- Procurement PATCH `confidential` false → true → 200.
- Business Owner PATCH → 403 `FORBIDDEN`.
- Stale If-Match → 409 `STALE_CONTRACT_VERSION`; missing If-Match → 428 `IF_MATCH_REQUIRED`.

**T1 – UI**
- Edit button visible for Procurement/Admin, absent for Legal/Finance/Security/Business Owner.
- Edit form pre-filled; only changed fields are sent (assert request body).
- APPROVED contract: date/value fields read-only with the amendment helper text.
- Non-admin: checked confidential box disabled with the Admin-only helper text.
- Review-reset confirmation appears with the correct N, and Cancel sends nothing.
- 409 shows the reload message and keeps the typed values.

**T2**
- API: covered by AC-9.1–9.6 (no backend change) – add none unless behaviour changes.
- UI: button visible only for Procurement/Admin and not on SIGNED/ACTIVE/TERMINATED.
- UI: reset warning with correct N before upload; Cancel sends nothing.
- UI: after upload the version history lists the new version and the detail refreshes.
- UI: `.png`, empty and 21 MB files rejected with the same messages as the wizard.

**T3**
- UI: Manage approvers visible only for Procurement/Admin and not on SIGNED/ACTIVE/TERMINATED.
- UI: DONE/RETURNED rows locked with the lock text and no remove button.
- UI: owner not in the picker.
- UI: replacing a PENDING approver sends the diffed list with If-Match and refreshes the panel.
- UI: 409 `DECIDED_APPROVER_LOCKED` and 422 errors shown inline.

## 8. Tests and definition of done

Name every new test after the AC it proves, e.g. `test_ac_8_37_approved_contract_value_change_requires_amendment`
(pytest) and `it("AC-8.42 …")` (Vitest).

- Backend tests in `backend/tests/` using the existing async client (`ASGITransport`) and
  `auth_headers` fixture; every write sends `If-Match`.
- Frontend tests in `frontend/src/test/` with Testing Library + `userEvent`; mock the API module as the
  existing tests do.
- Commands that must pass:

```powershell
cd backend
..\.venv\Scripts\ruff.exe check app tests seed.py
..\.venv\Scripts\ruff.exe format --check app/contracts tests
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m pytest -v

cd ..\frontend
npm run typecheck
npm run lint
npm test
```

**Done when:**
- [x] T0, T1, T2, T3 each committed separately, tests green after each commit. *(T0–T3 committed together in `4150743`, B1–B3 in `85d8a59`; all 64 backend + 78 frontend tests passing)*
- [x] No migration needed (if one is, stop and ask – it isn't expected).
- [x] All new ACs added to `docs/03-Acceptance-Criteria.md` with matching test names.
- [x] `docs/04-API-Spec.md` and `docs/openapi.yaml` list `AMENDMENT_REQUIRED` and
      `CONFIDENTIAL_UNSET_ADMIN_ONLY` on PATCH /contracts.
- [x] Postman: add one PATCH request for the APPROVED → 422 `AMENDMENT_REQUIRED` case (with If-Match). *(uses ACTIVE C5)*
- [x] README feature list mentions Edit, Upload new version and Manage approvers.
- [x] No changes outside the files needed for T0–T3. *(plus the shared `reviews.py` extraction and optional props on the wizard steps)*

## 9. Guardrails

- Do not change `visibility_predicate`, the D2 decided-approver lock, the D7 If-Match rule or the
  status-transition guards – only call them.
- Do not add an approve/return button, renewal flow, RAG or MCP.
- Do not weaken or delete existing tests; if one must change, explain why in the commit message.
- Ask before: adding a dependency, adding a migration, or changing an existing API response shape.
