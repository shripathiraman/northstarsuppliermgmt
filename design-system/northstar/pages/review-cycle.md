# Unified Review Cycle Panel & Reviewer Screen Page Rules

> Overrides [MASTER.md](../MASTER.md) where specified. Applies to `ReviewCyclePanel`, `ReviewPanelModal`, `OpenCycleModal`, `AssignStepsModal`, `ResubmitCycleModal`, `DelegateStepModal`, `RenewalOutcomeModal`, and `RecordNoticeModal`. Supersedes [renewal.md](renewal.md).

## Layout & Placement
- Rendered as a single **Review cycle** card (`aria-label="Review cycle"`) in the right workspace aside above **Recent activity**, replacing separate Approvals and Renewal panels.
- Displays purpose badge (`Initial approval` / `Amendment` / `Renewal`), cycle status + current round (`Round N`), required roles summary, sequential step list (`#1`, `#2`, …), overdue badges, delegated badges, return reasons/owner responses, and collapsible **History** of round events and prior cycles.
- Uses design-system tokens (`--color-card`, `--color-border`, `--color-surface-subtle`, `--color-info-*`, `--color-success-*`, `--color-warning-*`, `--color-danger-*`) and Lucide React icons only.

## Entry Gate, Role Gating & State Limits
- **Open review cycle / Start renewal or amendment**, **Assign/Manage reviewers**, **Submit for review**, and **Resubmit for review**: visible only to contract owner, `PROCUREMENT`, or `ADMIN` when the cycle is in the eligible state (`OPEN` / `RETURNED`).
- **Submit for review** is rendered disabled while `OPEN` with inline `blocking_reasons` until:
  1. a document version is attached,
  2. all required roles (`LEGAL` always; `FINANCE` above `FINANCE_REVIEW_THRESHOLD`; `SECURITY` for IT/Software/Cloud) are assigned, and
  3. every step `due_date` is strictly in the future and before `notice_deadline` (when `notice_deadline > today`).
- **Admin prohibition:** `ADMIN` never sees `Approve`, `Return`, `Reject`, or `Record outcome` action buttons (D5); only **Delegate** is available to reassign a step cleanly with an audit trail.
- **Renewal self-decision prohibition:** `Record outcome` is hidden for `ADMIN` and any user who participated as a reviewer on the cycle.

## Reviewer Screen (`ReviewPanelModal`)
- Accessible from **Review & decide** (accent CTA when user holds the active `IN_REVIEW` step) or **Open review screen** (read-only view).
- Displays: attached document version + `View document` action, **What changed** diff against baseline approved version, **Key terms** card (`value`, `currency`, `uplift`, `start_date`, `expiry_date`, `notice_period_days`, `notice_deadline`, `auto_renewal`), role checklist checkboxes, and **Approve** / **Return** (requires category + reason) / **Reject** (requires category + reason + explicit second-click confirmation).
- **"Recorded: …"** banner renders strictly when `recorded_decision_current_round` is present for the active round (no seeded pop-up text).

## Concurrency & Accessibility
- All dialogs use `ModalShell` (focus trap, Escape close, focus restore).
- All mutations use `withRequestConcurrency({ ifMatch, idempotencyKey })`.
