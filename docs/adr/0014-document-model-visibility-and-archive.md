# ADR-0014: Document model, visibility, and archive

- **Status:** Accepted (2026-12-01)
- **Context:** CC-08 introduces contract attachments, supplier compliance documents, and a controlled document library alongside the existing main agreement versions (`contract_versions`).
- **Decision:**
  1. **Generic document model (`M2`):** Keep `contract_versions` and `contract_version_files` unchanged so CC-06 review cycles, signing, and activation are untouched. Store all other managed documents in `documents`, `document_versions`, and `document_files` with `owner_type` (`CONTRACT` | `SUPPLIER` | `LIBRARY`).
  2. **Typed rules & expiry (`D-2`, `M5`):** `ISO_CERTIFICATE` and `INSURANCE_CERTIFICATE` require `expiry_date`. Active supplier compliance documents drive 60/30/0-day reminders to Procurement and a computed `compliance_expired` flag without automatically mutating supplier status or risk rating.
  3. **Visibility in SQL (`M1`, `M3`, `M8`):**
     - `LIBRARY` documents are visible to all signed-in users (editable/archivable by `PROCUREMENT` and `ADMIN` only).
     - `SUPPLIER` documents are visible to all signed-in users except `FINANCIAL_STATEMENT`, which is restricted to `PROCUREMENT`, `FINANCE`, and `ADMIN`.
     - `CONTRACT` attachments inherit the parent contract's `visibility_predicate` in SQL so confidential contracts never leak titles, file names, or snippets.
  4. **Archive instead of delete (`M6`):** Documents are never hard-deleted. Archiving (`PROCUREMENT` / `ADMIN`, reason required) hides the document from default lists, keyword search, and future CC-10 RAG indexing while preserving all versions and audit events.
  5. **Text extraction (`M7`):** Extract text per PDF page (`pypdf`) and per DOCX heading section (`python-docx`) into `document_texts` asynchronously after upload commit. Extraction failures never block uploads.
- **Consequences:** CC-10 RAG can index `document_texts` directly without re-parsing binary files, and every document action remains auditable and visibility-safe.
