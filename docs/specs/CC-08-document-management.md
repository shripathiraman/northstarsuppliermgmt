# CC-08 – Document management (contract attachments, supplier compliance, library) and text extraction

> **Status:** Approved by product owner on 3 Dec 2026 – M1 confirmed 1 Dec; M2–M8 (incl. M7 pypdf) confirmed 3 Dec, after the build of 1–2 Dec. Built as specified.
>
> **Follows:** `CLAUDE.md` workflow (`spec-driven-development` → `planning-and-task-breakdown` → `incremental-implementation` + `test-driven-development`; `api-and-interface-design`, `fastapi-best-practices`; `security-and-hardening` for upload validation, visibility and audit; `frontend-ui-engineering`, `ui-ux-pro-max`, `accessibility-engineering` for UI).
> **Depends on:** CC-07 (contract page Documents tab, Supplier 360 page, supplier risk fields).
> **Feeds:** CC-10 RAG + MCP – CC-10 chunks and embeds the text this spec extracts; it must not re-parse files.
> **First commit:** commit this approved spec file before starting T0.

---

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Done | `c47ad34` | `0015_documents_and_text_extraction.py`, enums, ORM, `pypdf` |
| T1 | Done | `9a793b2` | `Extractor` protocol, PDF/DOCX extraction, upload hook, `scripts/extract_all.py` |
| T2 | Done | `e8fee56` | `/documents` CRUD, SQL visibility, versioning, duplicate check, archive |
| T3 | Done | `e94178a` | `/documents/search` over extracted text, snippet builder, audit |
| T4 | Done | `a2fc7d5` | `compliance_expired` on `/suppliers` & overview, 60/30/0-day reminders |
| T5 | Done | `d985e66` | Library, supplier compliance, and contract attachment seed + extraction |
| T6 | Done | `552331c` | Contract & Supplier 360 Documents tabs, modals, drawer, compliance badges |
| T7 | Done | `9736be1` | `/documents` page, Library tab, inside-document search, sidebar route |
| T8 | Done | `docs(CC-08 T8)` | ADR-0014, OpenAPI, docs 03–10, design-system pages, Postman, CHANGELOG |

**Deviations from this spec** – none.
**Verification** – Backend CC-08 suite: 16/16 passed (`test_text_extraction.py`, `test_documents_api.py`, `test_documents_visibility.py`, `test_document_search.py`, `test_compliance_reminders.py`); `ruff check` passed; `alembic` upgrade/downgrade/upgrade passed; `seed.py` + `extract_all.py` extracted 22/22 seeded versions; Frontend: `typecheck`, `lint`, `npm test` (21 files, 114 tests), and `npm run build` passed. (Full backend `pytest` against the pre-mutated local dev DB had 102 passed and 8 pre-existing baseline failures due to extra review cycles/notifications in the local dev DB prior to CC-08.)

---

## 1. Why

Today the only documents are versions of the main agreement (`contract_versions`). Discovery asks for much more:

- **Q67** – trusted sources are: signed agreement and amendments, **procurement policy**, **clause templates**, **supplier compliance documents**. Three of the four have no home. RAG (CC-10) can only cite what is stored.
- **Q51** – key dates include **certificate expiry**; **Q13** – Facilities needs insurance, IT needs security/data review evidence.
- **Q22** – drafts come from the Northstar template, the supplier's template or last year's copy ("risk of copying old clauses"): templates need one controlled place.
- **Q23 / Q50** – "final_v2" confusion, want a clear current label and full history – already solved for the agreement, not for anything else.
- **Q34** – "near-identical attachments" are a duplication pain point.
- **Q61** – everything auditable; nothing silently removed.
- **CC-07 S2** – the automatic risk flag for expired compliance documents was deferred to this spec.

## 2. Scope

| ID | Item | In |
|---|---|---|
| D-1 | Generic `documents` + `document_versions` for three owners: **contract attachments**, **supplier documents**, **library** | ✅ |
| D-2 | Typed documents with per-type rules (expiry date required for certificates/insurance) | ✅ |
| D-3 | Versioning for every document: upload new version → previous superseded; current label; history; view; download | ✅ |
| D-4 | Archive instead of delete (M6) | ✅ |
| D-5 | Duplicate file warning (same SHA-256 already stored on the same owner) | ✅ |
| D-6 | Text extraction on upload for **all** files, incl. existing `contract_versions`; per page/section; status; backfill script | ✅ |
| D-7 | Supplier compliance expiry reminders and automatic "Compliance expired" flag on Supplier 360 | ✅ |
| D-8 | Documents UI: contract page Documents tab (agreement + attachments), Supplier 360 Documents tab, new **Documents** page (all visible documents + Library) | ✅ |
| D-9 | Keyword search inside documents (extracted text) with snippet, visibility-safe | ✅ (cut first if late) |
| – | Semantic search, Q&A, citations, embeddings | ❌ CC-10 |
| – | OCR for scanned PDFs | ❌ backlog – scanned files show "Not searchable (no text layer)" |
| – | Document redline / compare | ❌ backlog |
| – | Template-based contract drafting | ❌ backlog |
| – | Object storage / SharePoint sync | ❌ backlog ([ADR-0009](../adr/0009-legacy-sharepoint-link-reference-only.md) unchanged) |

## 3. Decisions

### Confirmed by product owner (1 Dec 2026)

| ID | Decision |
|---|---|
| **M1** | Library documents (policies, templates) are uploaded, versioned and archived by **Procurement and Admin only**; visible to all signed-in users. |

### Proposed – confirm at approval

| ID | Question | Recommended | Why |
|---|---|---|---|
| **M2** | Data model | Keep the **main agreement** in `contract_versions` unchanged (review cycles, signing and activation depend on it). Add generic `documents` / `document_versions` / `document_files` for everything else. | No risk to CC-06 logic two days before the demo; one model for all new document kinds. |
| **M3** | Who sees supplier documents | All signed-in users, **except** `FINANCIAL_STATEMENT`: Procurement, Finance, Admin only. | Compliance evidence is useful to every reviewer (Q13); financials are sensitive (Q41 "broad document access" is a real risk). |
| **M4** | Who uploads contract attachments and supplier documents | Procurement, Admin, and the **contract owner** for that contract's attachments. Supplier documents: Procurement and Admin. | Owners hold SOWs and correspondence; the agreement itself keeps today's rules. |
| **M5** | Compliance expiry | Reminders at **60 / 30 / 0 days** to active Procurement users (in-app + simulated email, deduplicated like CC-03). Expired current version → computed `compliance_expired` flag on the supplier ("Compliance expired" badge on list and Supplier 360). **No automatic status or risk-rating change** – a person decides (S2). | Q51 dates; Q70 people decide risk acceptance. |
| **M6** | Delete | No delete. **Archive** (Procurement/Admin, reason required) hides the document by default, keeps all versions and audit, excludes it from search and from CC-10 indexing. | Q61 audit; Q49 no hidden change. |
| **M7** | PDF text extraction | Add dependency **`pypdf`** (pure Python, BSD licence). DOCX via existing `python-docx`. No OCR. | Already listed in the CC-05 draft; needed by CC-10 anyway. **Dependency approval needed per CLAUDE.md.** |
| **M8** | Confidential contracts | Attachments inherit the contract's visibility exactly (`visibility_predicate` via the parent contract). | Q68: no leaking text, summaries or file names. |

ADR to add: **ADR-0014 Document model, visibility and archive** (M2–M6, M8).

## 4. Data model, API & UI contract

### 4.1 Migration `0015_documents_and_text_extraction.py`

Enums:
- `document_owner_type`: `CONTRACT`, `SUPPLIER`, `LIBRARY`
- `document_type`:
  - contract: `SOW`, `NDA`, `ANNEX`, `AMENDMENT_LETTER`, `CORRESPONDENCE`, `OTHER_CONTRACT`
  - supplier: `ISO_CERTIFICATE`, `INSURANCE_CERTIFICATE`, `DATA_PROCESSING_AGREEMENT`, `FINANCIAL_STATEMENT`, `COMPANY_REGISTRATION`, `OTHER_SUPPLIER`
  - library: `POLICY`, `CLAUSE_TEMPLATE`, `CONTRACT_TEMPLATE`, `DELEGATION_MATRIX`
- `document_status`: `ACTIVE`, `ARCHIVED`
- `extraction_status`: `PENDING`, `EXTRACTED`, `NO_TEXT`, `FAILED`

Tables:
- `documents` – `id`, `owner_type`, `contract_id` NULL FK, `supplier_id` NULL FK, `doc_type`, `title` (≤200), `description` (≤500) NULL, `expiry_date` NULL, `status`, `archived_reason` NULL, `current_version_no`, `created_by`, `created_at`, `updated_at`, `version` (optimistic lock). CHECK: exactly the owner FK matching `owner_type` is set; CHECK: `doc_type` belongs to `owner_type`.
- `document_versions` – `id`, `document_id` FK, `version_no`, `file_name`, `mime_type`, `size_bytes`, `sha256`, `note` NULL, `uploaded_by`, `uploaded_at`, `superseded_at` NULL. UNIQUE (`document_id`, `version_no`).
- `document_files` – `version_id` PK/FK, `content` BYTEA (same pattern as `contract_version_files`).
- `document_texts` – `id`, `source_kind` (`CONTRACT_VERSION` | `DOCUMENT_VERSION`), `contract_version_id` NULL FK, `document_version_id` NULL FK, `page_no` NULL, `section` NULL (≤200, e.g. "§5 Notice"), `text`, `extracted_at`. Index for keyword search: `pg_trgm` GIN on `text` **only if the extension is already available**; otherwise plain ILIKE (volume is small). Ask before enabling a new extension.
- `extraction_status` + `extraction_error` columns on **both** `contract_versions` and `document_versions`.
- Audit actions: `DOCUMENT_CREATED`, `DOCUMENT_VERSION_UPLOADED`, `DOCUMENT_UPDATED`, `DOCUMENT_ARCHIVED`, `DOCUMENT_VIEWED` (reuse if existing), `DOCUMENT_SEARCHED`, `TEXT_EXTRACTED` (failures only, to keep the log readable).
- Notification types: `COMPLIANCE_EXPIRING`, `COMPLIANCE_EXPIRED`.
- Downgrade drops the new tables, columns and enums.

Rules:
- `ISO_CERTIFICATE`, `INSURANCE_CERTIFICATE` require `expiry_date`; other types allow it optionally.
- Upload validation reuses `validate_and_read_upload` (magic bytes, PDF/DOCX only, `max_upload_bytes`, safe file name).
- Duplicate: same SHA-256 already on a non-archived document of the same owner → 409 `DUPLICATE_FILE` with the existing document id (only if visible); client resends with `acknowledge_duplicate=true` → accepted and audited.

### 4.2 Extraction service (`backend/app/documents/extraction.py`)

- `extract(bytes, mime) -> list[Segment(page_no, section, text)]`: PDF per page (`pypdf`); DOCX per heading section (`python-docx`, heading styles start a new section).
- Runs **after** the upload transaction commits, in the same request via a background task; failure never fails the upload – sets `FAILED` + error, audits `TEXT_EXTRACTED` failure.
- Empty text on a PDF → `NO_TEXT` ("Not searchable – no text layer").
- Behind an `Extractor` protocol injectable through `app.dependency_overrides` for tests.
- Hooked into **both** `upload_version` (agreement) and document version upload.
- `backend/scripts/extract_all.py` backfills every existing file (idempotent: replaces rows for a version). Seed runs it at the end.

### 4.3 API (`backend/app/documents/`, router → service → repository)

| Method | Path | Notes |
|---|---|---|
| `GET` | `/documents` | All documents the user may see. Filters: `owner_type`, `doc_type` (repeatable), `contract_id`, `supplier_id`, `expiring_within_days`, `include_archived` (Procurement/Admin), `q` (title/description/file name). Paginated. Visibility: contract docs via `visibility_predicate`; supplier docs per M3; library to all. |
| `POST` | `/documents` | Multipart: metadata + first file; `Idempotency-Key`; role rules M1/M4; returns document with current version. |
| `GET` | `/documents/{id}` | Metadata + version history. 404 if not visible (same body as unknown). |
| `PATCH` | `/documents/{id}` | Title, description, expiry date; `If-Match`. |
| `POST` | `/documents/{id}/versions` | New version; `If-Match` on the document; supersedes previous; `Idempotency-Key`. |
| `POST` | `/documents/{id}/archive` | `{reason}`; `If-Match`; Procurement/Admin. |
| `GET` | `/documents/{id}/versions/{version_id}/file` | Streams file; audits `DOCUMENT_VIEWED`. |
| `GET` | `/documents/search` | `q` (≥3 chars) over `document_texts` of visible, non-archived current versions **and** current agreement versions of visible contracts. Returns `[{source_kind, document_id or contract_id, title, owner label, version_no, page_no, section, snippet}]` (snippet ≤ 240 chars around the match). Audits `DOCUMENT_SEARCHED` with query length and result count (not the query text). |
| `GET` | `/suppliers/{id}/overview` | (CC-07) gains `compliance: {expired: [...], expiring_60d: [...]}` and `compliance_expired: bool`. |
| `GET` | `/suppliers` | Row gains `compliance_expired`. |

All lists and search compute visibility **inside the SQL**; error details never contain titles or file names of invisible documents.

### 4.4 Reminders

Extend the existing `run-reminders` job: for each `ACTIVE` supplier document of type `ISO_CERTIFICATE` / `INSURANCE_CERTIFICATE` / `DATA_PROCESSING_AGREEMENT` with `expiry_date`, send `COMPLIANCE_EXPIRING` at 60 and 30 days and `COMPLIANCE_EXPIRED` on/after day 0, once per document + milestone (dedupe key), to active Procurement users; email log row as in CC-03.

### 4.5 UI

- **Contract page → Documents tab** (CC-07): two sections – **Agreement** (existing versions list + viewer, unchanged rules) and **Attachments** (table: type, title, current version, uploaded by/at, text status icon; actions: View, Upload new version, Archive). "Add attachment" dialog: type, title, description, file (drag-and-drop + button), duplicate warning flow.
- **Supplier 360 → Documents tab**: compliance table with expiry column and status chips (`Valid`, `Expires in n days`, `Expired`) – text + icon, not colour alone; header badge "Compliance expired" when applicable; "Add document" for Procurement/Admin.
- **New sidebar item "Documents"** (`/documents`, all roles): tabs **All documents** (filters: owner, type, expiring within, archived toggle for Procurement/Admin) and **Library** (policies and templates, grouped by type). Search box with two modes: "Titles" (default) and "Inside documents" (D-9) showing snippets with page/section and a link that opens the viewer at that version.
- **Document detail drawer**: metadata, version history (current marked, superseded greyed with date), text status ("Searchable", "Not searchable – no text layer", "Extraction failed"), audit trail.
- **Viewer**: reuse `DocumentViewer` (PDF inline, DOCX via mammoth) for all document kinds.
- Design-system page: `design-system/northstar/pages/documents.md`; update `contract-page.md`, `supplier-360.md`.

### 4.6 Seed (demo data, also the RAG corpus for CC-10)

Text-bearing PDFs/DOCX generated by `seed.py` (existing generator), with real clause headings (§Term, §Notice, §Price & payment, §Liability, §Data protection, §Termination):
- Library: "Procurement SOP v2" (POLICY), "Delegation matrix 2026 (synthetic)" (DELEGATION_MATRIX), "Northstar Master Services Agreement template" (CONTRACT_TEMPLATE), "Standard notice & renewal clauses" (CLAUSE_TEMPLATE).
- Supplier: Northwind Cloud ISO 27001 certificate expiring in ~20 days; Meridian Facilities insurance certificate **expired** (→ "Compliance expired"); Apex IT DPA; Vertex Software financial statement (M3 restricted).
- Contract attachments: SOW on C1 (two versions), NDA on C4, correspondence on confidential C7 (leakage test fixture).
- Seed ends with `extract_all`.

## 5. Tasks

- **T0 – Migration, enums, ORM, dependency:** `0015_documents_and_text_extraction.py`, models, audit + notification enums, add `pypdf` to `requirements.txt` (after M7 approval). Test: upgrade/downgrade round trip.
- **T1 – Extraction service:** `Extractor` protocol, PDF/DOCX segmenters, status handling, hook into agreement `upload_version`, `scripts/extract_all.py`. Tests with seeded sample files incl. a no-text PDF.
- **T2 – Documents domain API (create, read, list, update, version, archive, file):** role rules M1/M3/M4, visibility via parent contract, duplicate warning, `If-Match` / `Idempotency-Key`, audit.
- **T3 – Keyword search:** `/documents/search` over agreement + document texts, visibility-safe, snippet builder, audit.
- **T4 – Compliance:** supplier overview/list `compliance_expired`, reminders 60/30/0 in `run-reminders`, notifications + email log.
- **T5 – Seed:** §4.6 documents, generator clause text, run extraction.
- **T6 – UI: contract Documents tab + Supplier 360 Documents tab + dialogs** (add, new version, archive, duplicate warning, drawer).
- **T7 – UI: Documents page + Library + search modes**, sidebar entry, deep links (`/documents?…`).
- **T8 – Docs, OpenAPI, Postman & evidence:** ADR-0014, `docs/03` (US-19), `docs/04` + regenerated openapi, `docs/05` (ER + seed), `docs/06` (upload → extract flow; compliance reminder flow), `docs/07` + design-system pages, `docs/08` (documents package, extraction), `docs/09`, `docs/10` (document management → Real; OCR, redline → Backlog), Postman, README, CHANGELOG.

One commit per task: `feat(CC-08 Tn): …`, final `docs(CC-08 T8): …`.

## 6. Acceptance criteria to add (`US-19`, `AC-19.x`) – minimum

- Procurement adds an ISO certificate without expiry date → 422; with expiry → created as v1, current.
- Uploading a new version marks the previous one superseded with date; history lists both; only the current one is searchable.
- Business Owner who owns C1 adds an SOW to C1; a Business Owner who does not own C1 gets 403 + `PERMISSION_DENIED` audit (M4).
- Non-Procurement user cannot upload or archive library documents; sees them in Library (M1).
- Legal user cannot see or open the Vertex financial statement (404, same body as unknown id); Finance can (M3).
- Unassigned user: confidential C7's attachment never appears in `/documents`, `/documents/search`, supplier overview counts, or error details – title and file name included (M8).
- Same file uploaded twice to the same owner → 409 `DUPLICATE_FILE`; with acknowledgement → accepted and audited.
- Archive requires a reason; archived documents disappear from default lists and search; Procurement can list them with `include_archived`; versions and audit remain.
- Extraction: text PDF → `EXTRACTED` with page numbers; DOCX → sections by heading; image-only PDF → `NO_TEXT`; extractor exception → upload still 201, status `FAILED`.
- Keyword search returns snippet with page/section and version; query text is not stored in the audit event.
- Compliance: certificate expiring in 30 days → one `COMPLIANCE_EXPIRING` per milestone even if the job runs twice; expired → supplier shows "Compliance expired"; supplier status and risk rating unchanged.
- UI: every dialog traps focus and closes on Escape; status chips have text labels; drag-and-drop has a keyboard-accessible file button.

## 7. Tests and definition of done

- Backend: `tests/test_documents_api.py`, `tests/test_documents_visibility.py` (leakage – mandatory), `tests/test_text_extraction.py`, `tests/test_document_search.py`, `tests/test_compliance_reminders.py` (`test_ac_19_<n>_…`).
- Frontend: `Documents.test.tsx`, `ContractDocumentsTab.test.tsx`, `SupplierDocumentsTab.test.tsx` (`it("AC-19.<n> …")`).
- Commands: `ruff check app tests seed.py`, `alembic upgrade head` + `downgrade -1` + `upgrade head`, `pytest -v`, `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`; run `scripts/extract_all.py` on a fresh seed and confirm every seeded file is `EXTRACTED` (except the deliberate `NO_TEXT` fixture).
- Manual check: 375 / 768 / 1024 / 1440 px on the Documents page and both tabs; keyboard-only upload; dark mode.
- Docs: every item in `CLAUDE.md` Definition of Done (T8).

## 8. Guardrails

- **Always:** visibility inside SQL for lists, search, counts and snippets; upload validation (magic bytes, size, safe names) for every new upload path; `If-Match` on updates, `Idempotency-Key` on creates; append-only audit.
- **Ask first:** adding `pypdf` (M7); enabling `pg_trgm` or any other extension; any change to `contract_versions` semantics or the CC-06 signing/activation logic.
- **Never:** hard-delete a document or version; return text, snippets, titles or file names from documents the user cannot see; store raw search queries for confidential results in audit; let extraction failure block an upload.

## 9. If time runs out before 4 Dec (cut in this order)

1. D-9 keyword search inside documents (CC-10 RAG covers the demo need).
2. Document detail drawer audit trail (audit log still records it).
3. Duplicate file warning (D-5).
Never cut: typed supplier and library documents, versioning, visibility rules, text extraction (CC-10 depends on it), compliance expiry flag.
