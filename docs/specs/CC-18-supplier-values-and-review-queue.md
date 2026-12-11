# CC-18 – Supplier value accuracy and review queue

> **Status:** Approved by the product owner on 11 Dec 2026 (request to fix the review findings)

## 0. Delivery status

| ID | Status | Notes |
|---|---|---|
| T1 | Implemented | Supplier 360 uses the portfolio's shared live-contract predicate for value totals. |
| T2 | Implemented | KPI titles wrap, and the six-card layout starts at 2xl. |
| T3 | Implemented | Supplier table uses compact fixed columns in a contained, min-width-safe scroll region. |
| T4 | Implemented | Added `/my-reviews`, the personal Awaiting me queue, and return navigation from contracts. |
| T5 | Implemented | Updated acceptance criteria, screen rules, and change log. |

## 1. Why

The live review found that Supplier 360 labeled a total as **Active value** while including a contract in review. The portfolio defines live value as signed and active contracts that have not expired. The review also found clipped KPI headings and a supplier directory that required horizontal scrolling at a desktop viewport. Reviewers currently reach pending work through the workspace and individual contracts; the PRD identifies a My reviews queue as a pilot-readiness need.

## 2. Scope

| ID | Item | In |
|---|---|---|
| S1 | Share the same live contract predicate between portfolio and Supplier 360 value totals. | Yes |
| S2 | Adjust KPI grid breakpoints and heading wrapping so titles remain visible. | Yes |
| S3 | Make the supplier register fit common desktop widths; keep horizontal scrolling available at narrow widths. | Yes |
| S4 | Add a My reviews navigation route that filters to the signed-in user's active review steps, with a return path from a contract detail. | Yes |
| S5 | Clear unrelated workspace filters when entering My reviews; allow search and contract selection. | Yes |
| S6 | Add real SSO/ERP/email/signature integrations, data migration, or key revocation. | No |

## 3. Decisions

- Supplier **Active value** means values for `SIGNED` and `ACTIVE` contracts that are not expired or terminated, matching Portfolio overview's live-value rule.
- My reviews reuses the existing visibility-safe `AWAITING_ME` contract bucket; it does not add or alter an API endpoint.
- Opening a contract from My reviews and returning to the list returns to My reviews.
- The supplier table may continue to scroll horizontally on narrow screens. Common desktop widths must show the operational columns without horizontal scrolling.

## 4. Acceptance criteria

- **AC-18.8:** Supplier 360 Active value sums only visible, valued, non-expired `SIGNED` and `ACTIVE` contracts, grouped by currency.
- **AC-25.1:** A signed-in user can open My reviews and see only contracts with an active review step assigned to that user; selecting a contract and returning brings them back to the queue.
- **AC-25.2:** Portfolio KPI titles remain fully readable at 1280 px and 1440 px viewport widths.
- **AC-25.3:** The supplier register shows its operational columns without horizontal scrolling at 1280 px; at narrow viewport widths the table remains usable with contained horizontal scrolling.

## 5. Guardrails

- Preserve server-side visibility, role permissions, and sequential review rules.
- Do not change contract lifecycle or value calculation rules used by the dashboard.
- Do not suppress the historic secret finding or rewrite git history as part of this UI/data task.

## 6. Verification

Focused backend and frontend regression tests are still required before merge; they were not run as part of this implementation. The secret-scanning finding is tracked separately in CC-14 T1 and can only be cleared after the Groq credential owner revokes and rotates the exposed key.
