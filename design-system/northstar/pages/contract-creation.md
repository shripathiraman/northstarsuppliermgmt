# Contract Creation Page Overrides

> **PROJECT:** Northstar
> **Written:** 2026-11-29 (CC-02 T7, by hand from the built components – describes what is built)
> **Page Type:** Multi-step form (wizard)

> ⚠️ **IMPORTANT:** Rules in this file **override** the Master file (`design-system/northstar/MASTER.md`).
> Only deviations from the Master are documented here. For all other rules, refer to the Master.

---

## Page-Specific Rules

### Layout Overrides

- Opened from the sidebar **Contract Creation** (new contract) or **Continue setup** in the contract detail (resume). Visible to Procurement and Admin only.
- **Stepper** (`CreateContractWizard/WizardHeader.tsx`): 1 **Contract Details** → 2 **Initial Document** → 3 **Assign Approvers**. Current step highlighted; completed steps marked.
- One step visible at a time, single column form in a card; actions right-aligned in a footer with a top border.

### Spacing Overrides

- Form fields stack with `--space-md`; field groups (dates, commercial, next action) separated by `--space-lg`.

### Typography Overrides

- No overrides – use Master typography. Required fields are marked `*` in the label.

### Color Overrides

- Duplicate banner uses `--color-warning-bg` / `--color-warning-fg` / `--color-warning-border` (extension tokens in `index.css`).
- No new colours.

### Component Overrides

- **Step 1 – Contract Details:** title, supplier (`SearchableSelect`, label `Name (SUP-nnnn · Country)`), owner, type, category (pre-filled from the supplier), start / expiry / notice period, value + currency, next action (text, owner, due), **Legacy location (SharePoint, reference only)** with hint "Optional link to the old SharePoint folder. The controlled copy is the document you upload in the next step.", **Confidential** checkbox. Errors inline under each field (`FieldError`), on blur and on submit.
  - Primary: "Save & Continue to Document" (first save → `POST`); after the contract exists: "Save changes & Continue to Document" (→ `PATCH`, never a second POST). The supplier cannot change after creation (message explains to cancel and create a new contract).
- **Duplicate banner** (step 1, `role="status"`, `aria-live="polite"`): "Possible duplicate: this supplier already has an open contract / N open contracts of the same type or with a similar title.", list of `ref · title · expires <date>`, and checkbox "This is not a duplicate – continue (your confirmation is recorded in the audit)". Submit is refused until it is ticked ([ADR-0005](../../../docs/adr/0005-duplicate-warning-not-block.md)).
- **Step 2 – Initial Document:** drag-and-drop zone or file picker, PDF/DOCX only, not empty, ≤ 20 MB; same checks and messages as Upload new version. **Back** to step 1 (new contract only).
- **Step 3 – Assign Approvers:** rows of role + user + due date, add/remove rows; the owner is never offered. **Back** to step 2.
- **Resume:** opens at step 2 when there is no current version, otherwise at step 3 with existing approvers pre-filled. No Back to step 1 on resume – details change through **Edit**. The list and detail show a "Setup incomplete" badge until both a document and an approver exist ([F8](../../../docs/06-Flows.md#f8-resume-an-unfinished-contract-and-back)).

---

## Page-Specific Components

- `components/contracts/CreateContractWizard/index.tsx` (state and submit), `WizardHeader.tsx`, `Step2VersionUpload.tsx`, `Step3ApproversReview.tsx`, `types.ts` (`validateSourceReference`, `calculateNoticeDeadline`).
- Reuses `SearchableSelect`, `FieldError`, `QuickSupplierModal` (register a supplier without leaving the wizard).

## Accessibility (built)

- Every input has a visible label; errors are linked with `aria-describedby` and announced (`role="alert"`); hints use `aria-describedby` when there is no error.
- Buttons have `cursor-pointer`; disabled primary shows `cursor-not-allowed` and reduced opacity while submitting ("Creating contract...").

## Recommendations

- Keep the three-step order; new fields go into the existing step that owns the data.
- Check 375 / 768 / 1024 / 1440 px when adding fields (single column holds on mobile).
