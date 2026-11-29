# Renewal Section & Dialogs Page Rules (Superseded by CC-06)

> **Superseded by [review-cycle.md](review-cycle.md) (CC-06 / ADR-0012).** Legacy `RenewalSection` and `RenewalDialogs` have been replaced by `ReviewCyclePanel`, `ReviewPanelModal`, `RenewalOutcomeModal`, and `RecordNoticeModal`. Kept only for historical reference.

## Layout & Placement
- Rendered inside `ContractDetail` below the action bar when the contract is `APPROVED`, `SIGNED`, `ACTIVE`, or has existing renewal cases.
- Uses existing `--color-card`, `--color-border`, `--color-surface-subtle`, and status badge tokens (`--color-info-*`, `--color-success-*`, `--color-warning-*`, `--color-destructive`).
- All icons are Lucide React (`RefreshCw`, `CheckCircle2`, `RotateCcw`, `Send`, `ShieldAlert`, `Users`). No emojis.

## Role Gating & State Limits
- **Role-gated controls** are hidden for roles that can never use them:
  - Start renewal: hidden unless `PROCUREMENT`, `ADMIN`, or contract owner.
  - Assign reviewers / Resubmit / Final decision: hidden unless `PROCUREMENT` or `ADMIN` (and Final decision is hidden/disabled with reason for recommending owner or renewal reviewers per R1).
  - Owner recommendation: hidden unless contract owner.
- **State-based limits** (e.g., reviews not all `DONE`, outside 120-day window) disable the action or explain the prerequisite clearly.

## Dialogs
- Every dialog uses `ModalShell` (focus trap, `Escape` to close, focus restored on close).
- Every write wraps API calls in `withRequestConcurrency({ ifMatch, idempotencyKey })`.
- `RENEW` requires `new_expiry_date` strictly after current `expiry_date`.
- `TERMINATE` displays an explicit warning that contract status transitions to `TERMINATED` only after notice proof is recorded.
- Notice proof displays an **On time** or **Late** badge based on `notice_on_time`.
