# ADR-0006: ERP is the supplier master – optional and simulated in MVP1 (decision D)

## Status
Accepted (2026-11-29)

## Context
The ERP supplier master controls supplier IDs and details (Q55). Northstar wants to read supplier data from ERP
long term and keep ERP as the official supplier system (Q56). For the weekend build a simulated integration is
acceptable (Q56, Q81), and live ERP integration is out of scope for v1 (Q79). New vendors sometimes arrive before
they are in ERP, so manual supplier entry must still work.

## Decision
- A `ErpSupplierAdapter` protocol with one implementation, `MockErpAdapter` (`backend/app/suppliers/erp.py`), reads
  the synthetic file `backend/data/erp_suppliers.json`.
- `GET /api/v1/erp/suppliers?q=` and `GET /api/v1/erp/suppliers/{erp_reference}` (Procurement and Admin) search the
  simulated master; results say whether the record is already registered.
- An ERP reference is **optional** on a supplier. When given, it must exist in ERP (`422 ERP_REFERENCE_NOT_FOUND`)
  and **ERP wins** on name and country (`422 ERP_DATA_MISMATCH`, message shows the ERP values).
- Suppliers without an ERP reference are returned with `erp_verified: false` and labelled **Unverified** in the UI.
- `ERP_MOCK_FAIL=true` simulates an outage: `503 ERP_UNAVAILABLE`; the UI offers Retry and manual entry still works.

## Consequences
- The real integration later replaces only the adapter (`get_erp_adapter`).
- Supplier data is not synchronised from ERP; a change in ERP is not reflected automatically (backlog, OD-5).
- Proven by AC-7.22–7.31 and `backend/tests/test_setup_duplicates_erp.py`,
  `frontend/src/test/BacklogFeatures.test.tsx`.

## Source
Q55, Q56, Q79, Q81; Week 8 brief slide 8 ("ERP supplier lookup – simulated for MVP"); CC-01 backlog item B3,
built 29 Nov 2026 (commit `85d8a59`); named decision D in [CC-02](../specs/CC-02-documentation-maintenance.md) T4.
