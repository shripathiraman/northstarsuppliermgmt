# Dialogs Page Overrides

> **PROJECT:** Northstar
> **Written:** 2026-11-29 (CC-02 T7, by hand from the built components – describes what is built)
> **Page Type:** Modal dialogs (shared frame + maintenance dialogs)

> ⚠️ **IMPORTANT:** Rules in this file **override** the Master file (`design-system/northstar/MASTER.md`).
> Only deviations from the Master are documented here. For all other rules, refer to the Master.

---

## Page-Specific Rules

### Layout Overrides

- **Frame:** every new dialog uses `components/common/ModalShell.tsx`. Overlay `fixed inset-0 z-50`, `bg-(--color-overlay)`, `backdrop-blur-xs`, `p-4`; panel `max-h-[90vh]`, `rounded-md`, `border-(--color-border)`, `bg-(--color-card)`, `shadow-xl`.
- **Header:** title `h3 text-base font-bold`, close button top-right (Lucide `X`, `aria-label="Close dialog"`), bottom border. The body scrolls (`overflow-y-auto`); the header never scrolls.
- **Widths:** `max-w-2xl` default (Upload new version), `max-w-3xl` (Edit contract), `max-w-4xl` (Manage approvers – table of rows).
- **Title pattern:** `<Action> · <contract_ref>`, e.g. "Edit contract · NS-2026-0001".
- **Footer:** Cancel (secondary, left of primary) and one primary action, right-aligned, top border.

### Spacing Overrides

- Header `px-5 py-3.5`; body sections use the Master `--space-md` / `--space-lg` scale.

### Typography Overrides

- No overrides – use Master typography. Field labels `text-xs font-semibold`; helper text `text-xs text-(--color-muted-foreground)`.

### Color Overrides

- Warnings (review reset, stale version) use the extension tokens in `frontend/src/index.css`: `--color-warning-bg`, `--color-warning-fg`, `--color-warning-border`, with Lucide `AlertTriangle`.
- Errors use `--color-destructive` and `role="alert"`.
- No new colours.

### Component Overrides

- **Locked fields** (approved contract): input read-only, Lucide `Lock` icon, helper "Approved – change through an amendment" ([ADR-0002](../../../docs/adr/0002-edit-rules-after-approval.md)).
- **Disabled with reason**: Confidential checkbox when checked and the user is not Admin – disabled, helper "Only an Admin can remove the confidential flag." ([ADR-0004](../../../docs/adr/0004-confidential-unset-admin-only.md)).
- **Locked rows** (Manage approvers): DONE/RETURNED rows show `Lock` + "Decision recorded – cannot be removed", no remove button, fields not editable.
- **Two-step confirm** for destructive side effects: the primary button first shows a warning ("Saving resets N completed reviews to Pending." / "Uploading a new draft resets N completed reviews to Pending."), then becomes "Confirm and save" / "Confirm upload". Cancel sends nothing.
- **Stale version (409)**: banner "This contract was changed by someone else. Reload to see the latest version." (Edit keeps typed values and offers Reload); Upload/Manage approvers ask to close and reopen.
- **Server errors (403/422)**: show the API message inline; nothing else changes.

---

## Page-Specific Components

| Component | File | Opens from | Visible to |
|---|---|---|---|
| `ModalShell` | `components/common/ModalShell.tsx` | – | – |
| Edit contract | `components/contracts/EditContractModal.tsx` | **Edit** (Lucide `Pencil`) in the contract detail | Procurement, Admin |
| Upload new version | `components/contracts/UploadVersionModal.tsx` | **Upload new version** (Lucide `Upload`) next to View source; hidden on SIGNED/ACTIVE/TERMINATED | Procurement, Admin |
| Manage approvers | `components/contracts/ManageApproversModal.tsx` | **Manage approvers** (Lucide `Users`) in the Approvals panel; hidden on SIGNED/ACTIVE/TERMINATED | Procurement, Admin |
| Register / edit supplier | `components/suppliers/QuickSupplierModal.tsx` | Suppliers screen, wizard step 1 | Procurement, Admin |
| Create / edit user | `components/users/UserModal.tsx` | Users screen | Admin |

---

## Accessibility (built)

- `role="dialog"`, `aria-modal="true"`, `aria-labelledby` = title id.
- Focus moves to the first enabled field on open; Tab / Shift+Tab are trapped inside; **Escape** closes; focus returns to the opener.
- Icons are `aria-hidden`; icon-only buttons have `aria-label`.
- **Known gap:** `QuickSupplierModal` and `UserModal` predate `ModalShell`. They set `role="dialog"` and `aria-modal` but do not trap focus or close on Escape. Move them to `ModalShell` in a future spec (behaviour change – out of scope for CC-02).

## Recommendations

- New dialogs: reuse `ModalShell`; never build a second frame.
- Hide role-gated triggers for roles that can never use them; disable state-limited actions with a visible reason.
- Respect `prefers-reduced-motion` (no entrance animation is used today).
