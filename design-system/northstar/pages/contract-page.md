# Contract Page (`/contracts/:id`)

Overrides `design-system/northstar/MASTER.md` where specified.

## Layout & Structure
- **Max width:** `max-w-6xl`, centered, `gap-5`.
- **Top bar:** Back link (`← Back to workspace`) using `--color-muted-foreground`.
- **Blocked-supplier banner (conditional):** `role="alert"`, `--color-danger-bg` / `--color-danger-border` / `--color-danger-fg`, `Ban` icon + reason.
- **Header card:** `--color-card`, `--color-border`, showing monospace `contract_ref`, status badge, confidential lock badge, open cycle overlay chip (`Amendment in progress` / `Renewal in progress`), title, supplier link (`→ /suppliers/:id`), owner, dates, and role/state-gated action buttons.
- **Start renewal (header, 5 Dec 2026, AC-17.9):** primary button (`--color-primary`, Lucide `RefreshCw`) first in the header actions when the contract is At risk / Due soon, `APPROVED`/`SIGNED`/`ACTIVE` and has no open cycle; shown to Owner, Procurement and Admin only; disabled with a `title` reason when the supplier is `BLOCKED`. Opens the existing `OpenCycleModal` with purpose `RENEWAL`.
- **Lifecycle stepper:** Horizontal `<ol>` with `aria-current="step"` on the active stage (`Draft → In review → Approved → Signed → Active`, plus `Terminated` / `Expired` end state). Uses icons + text labels, never colour alone.
- **Tabs (`role="tablist"`):** Arrow-key navigable (`ArrowLeft`/`ArrowRight`/`Home`/`End`), hash-synced (`#overview`, `#documents`, `#reviews`, `#amendments`, `#activity`).
- **Ask about this contract:** The scoped-assistant card sits below the detail content in the same centered `max-w-6xl` container. Stack its text and full-width button on narrow screens; place them side by side from `sm` upward.


## CC-08 Documents Tab Update
- **Agreement** section retains existing versions list, viewer, and adds `ExtractionStatusBadge` per version.
- **Attachments** section renders `ManagedDocumentsTable` (`CONTRACT` owner) with `Add attachment` (Procurement, Admin, Contract Owner), `New version`, `Archive`, `Details` drawer, and `DocumentViewer`.
