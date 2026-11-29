# ADR-0009: Legacy SharePoint link is a labelled reference, not the controlled copy

## Status
Accepted (2026-11-29)

## Context
The tracker records a SharePoint reference for every contract (Q53), and SharePoint stays a document source during
the transition (Q56). But the workspace must show one current, approved version (Q45, Q50); a second "source" link
next to it would bring back the wrong-version risk (Q19, Q23).

## Decision
- Contract field `source_reference` (optional, `https://` only, no spaces, ≤ 500 characters – pattern
  `^https://\S+$`; otherwise `422 VALIDATION_ERROR`). It can be cleared with `null` and stays editable after approval.
- Wizard step 1 label: **"Legacy location (SharePoint, reference only)"**, hint "Optional link to the old SharePoint
  folder. The controlled copy is the document you upload in the next step."
- Detail panel: a small link **"Legacy SharePoint folder"** (opens in a new tab) under the action buttons, followed
  by "– reference only. The controlled copy is the document under View source." The link is not shown when empty.
- **View source** always opens the controlled document stored in PostgreSQL, never the SharePoint link.

## Consequences
- Users can trace a contract back to its old folder during migration without treating it as authoritative.
- The link is not checked for reachability or permissions; SharePoint access stays governed by SharePoint.
- Proven by AC-8.24, AC-8.25, AC-8.30–8.32 and `backend/tests/test_suppliers_and_contracts.py`,
  `frontend/src/test/CreateContractWizard.test.tsx`, `frontend/src/test/ContractDetail.test.tsx`.

## Source
Q45, Q50, Q53, Q56; review item 7 "contract category and legacy link" (commit `f1c42ae`, migration
`0007_contract_category_and_source_reference`).
