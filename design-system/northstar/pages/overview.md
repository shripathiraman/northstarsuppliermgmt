# Portfolio Overview Page (`design-system/northstar/pages/overview.md`)

Overrides and extends `design-system/northstar/MASTER.md` for `/overview` (CC-12, Sidebar item **Overview**, first).
Uses existing tokens only – no new colours or fonts.

## Layout

- **Container:** `main`, `p-4 sm:p-6`, content `max-w-350` (1400 px, same as Workspace), vertical gap `gap-5`.
- **Header:** `h1` "Portfolio overview" (`text-lg font-bold`) with Lucide `Gauge`; sub-line `text-xs`
  `--color-muted-foreground`: "As of <business date> · contracts visible to you".
- **KPI titles:** short labels – Live value, Active, Notice ≤ 90 days, At risk, Awaiting me, In review (5 Dec 2026).
- **KPI grid:** `grid-cols-1` → `md:grid-cols-2` → `lg:grid-cols-3` → `2xl:grid-cols-6`; titles may wrap and must never truncate.
- **Needs action:** card below the KPI grid (`--color-card`, `1px --color-border`, `rounded-md`).

## Components

- **`KpiCard`** (`components/dashboard/KpiCard.tsx`): icon + title row, figure (`font-bold tabular-nums`), description
  (`text-xs`, muted). Clickable cards are `<button>` with `cursor-pointer`, a `ChevronRight` affordance, hover
  `--color-surface-subtle`, `focus-visible` ring `--color-ring`, `transition-colors 150ms` and
  `motion-reduce:transition-none`. Display-only cards (Notice ≤ 90 days) are a plain `<div>` – no chevron, no hover.
- **Figure tones** reuse the Workspace tile colours: At risk `--color-danger-fg`, Awaiting me `--color-accent-text`,
  Notice ≤ 90 days `--color-warning-fg`, others `--color-foreground`.
- **Live value:** one line per currency (`text-2xl`, or `text-lg` when several), formatted with `formatCurrency`;
  "+ n without value" in muted `text-xs`. Never a combined total.
- **`NeedsActionTable`** (`components/dashboard/NeedsActionTable.tsx`): semantic `<table>` from 768 px; below that rows
  become blocks with inline `md:hidden` labels. Contract cell is a `<button>` (ref in `font-mono` accent text + title);
  the whole row is also clickable for pointer users. Days left: "Passed n days ago" in `--color-danger-fg`, "Today",
  or "n days". Reason chips: At risk (danger tokens), Awaiting me (accent tokens), Due soon (warning tokens) – text label
  always present, never colour alone.

## States

- Loading: six `animate-pulse` skeletons (`motion-reduce:animate-none`), `aria-busy`, sr-only "Loading overview…".
- Error: `role="alert"` danger banner "Overview unavailable – Retry" with a Retry button (same pattern as StatusTiles).
- Empty: `role="status"` note "No contracts visible to you yet" above zero-valued cards.

## Accessibility

- Keyboard: every clickable card and every Needs action contract is a native button with a visible focus ring.
- Contrast: token pairs as used by StatusTiles and chips (≥ 4.5:1 in light and dark).
- Check at 375 / 768 / 1024 / 1440 px; no horizontal scroll at 375 px.
