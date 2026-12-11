# Data Model – Northstar Contract Workspace

PostgreSQL, schema `northstar`. All IDs are UUID (`gen_random_uuid()`). Timestamps are `timestamptz` (UTC); dates are
`date`. Source of truth: the SQLAlchemy models in `backend/app/*/models.py`, `backend/app/core/audit.py`
(`AuditEvent`) and `backend/app/core/concurrency.py` (`IdempotencyKey`), created by the Alembic migrations
`0001`–`0019` in `backend/alembic/versions/`.

## Entity–relationship diagram

Drawn from `Base.metadata` at migration `0019` (CC-15, 5 Dec 2026). Column types are simplified; `"nullable"` marks
optional columns. Long column lists are shortened to the keys and the columns that carry rules; the full lists are
in the models. Regenerate it when a table or column changes.

```mermaid
erDiagram
    users ||--o{ contracts : "owner_user_id"
    users |o--o{ contracts : "next_action_owner_id, created_by_user_id"
    suppliers ||--o{ contracts : "supplier_id"
    contracts ||--o{ contract_versions : "contract_id"
    contract_versions ||--|| contract_version_files : "version_id"
    contracts ||--o{ review_cycles : "contract_id"
    contract_versions |o--o{ review_cycles : "contract_version_id, baseline_version_id"
    review_cycles ||--o{ review_steps : "cycle_id"
    users ||--o{ review_steps : "reviewer_user_id, delegated_from_user_id"
    review_cycles ||--o{ review_round_events : "cycle_id"
    contracts |o--o{ documents : "contract_id (owner_type CONTRACT)"
    suppliers |o--o{ documents : "supplier_id (owner_type SUPPLIER)"
    documents ||--o{ document_versions : "document_id"
    document_versions ||--|| document_files : "version_id"
    contract_versions |o--o{ document_texts : "contract_version_id"
    document_versions |o--o{ document_texts : "document_version_id"
    document_texts ||--o{ document_chunks : "document_text_id"
    contracts |o--o{ audit_events : "contract_id"
    users ||--o{ audit_events : "actor_user_id"
    users ||--o{ idempotency_keys : "actor_user_id"
    users ||--o{ notifications : "user_id"
    contracts |o--o{ notifications : "contract_id"
    users ||--o{ email_log : "to_user_id"
    contracts |o--o{ email_log : "contract_id"

    users {
        uuid id PK
        string email UK
        string full_name
        enum role
        string department "nullable"
        string password_hash
        boolean active
        integer version
    }
    suppliers {
        uuid id PK
        string supplier_code UK
        string name
        char country
        string category
        string erp_reference UK "nullable"
        enum status "ONBOARDING | ACTIVE | BLOCKED | INACTIVE"
        enum risk_rating "nullable"
        string status_reason "nullable"
        uuid status_changed_by FK "nullable"
        integer version
    }
    contracts {
        uuid id PK
        string contract_ref UK
        string title
        uuid supplier_id FK "indexed (0019)"
        uuid owner_user_id FK
        enum contract_type
        enum category
        enum status
        date start_date
        date effective_date "nullable"
        date expiry_date
        integer notice_period_days
        date notice_deadline "generated"
        numeric value "nullable"
        char currency "nullable"
        string uplift "nullable"
        boolean auto_renewal
        uuid next_action_owner_id FK "nullable"
        boolean confidential
        uuid created_by_user_id FK "nullable"
        integer version
    }
    contract_versions {
        uuid id PK
        uuid contract_id FK
        integer version_no
        enum version_status
        boolean is_signed
        string file_name
        char sha256
        uuid uploaded_by FK
        enum extraction_status
        enum ingest_status
    }
    contract_version_files {
        uuid version_id PK,FK
        bytea content
    }
    review_cycles {
        uuid id PK
        uuid contract_id FK
        enum purpose "INITIAL_APPROVAL | AMENDMENT | RENEWAL"
        enum status
        integer round_no
        uuid contract_version_id FK "nullable"
        uuid baseline_version_id FK "nullable"
        numeric proposed_value "nullable"
        enum renewal_decision "nullable"
        date new_expiry_date "nullable"
        datetime notice_sent_at "nullable"
        integer version
    }
    review_steps {
        uuid id PK
        uuid cycle_id FK
        enum role
        integer sequence
        enum status
        uuid reviewer_user_id FK
        date due_date "nullable"
        jsonb checklist
        enum decision "nullable"
        uuid delegated_from_user_id FK "nullable"
    }
    review_round_events {
        uuid id PK
        uuid cycle_id FK
        integer round_no
        string event_type
        uuid actor_user_id FK "nullable"
        jsonb payload
    }
    documents {
        uuid id PK
        enum owner_type "CONTRACT | SUPPLIER | LIBRARY"
        uuid contract_id FK "nullable"
        uuid supplier_id FK "nullable"
        enum doc_type
        string title
        date expiry_date "nullable"
        enum status "ACTIVE | ARCHIVED"
        integer current_version_no
        integer version
    }
    document_versions {
        uuid id PK
        uuid document_id FK
        integer version_no
        string file_name
        char sha256
        uuid uploaded_by FK
        enum extraction_status
        enum ingest_status
    }
    document_files {
        uuid version_id PK,FK
        bytea content
    }
    document_texts {
        uuid id PK
        enum source_kind "CONTRACT_VERSION | DOCUMENT_VERSION"
        uuid contract_version_id FK "nullable"
        uuid document_version_id FK "nullable"
        integer page_no "nullable"
        string section "nullable"
        text text
    }
    document_chunks {
        uuid id PK
        uuid document_text_id FK
        enum source_kind
        string chunk_strategy
        integer chunk_index
        text text
        vector embedding "384 dims, nullable"
        string embedding_model "nullable"
    }
    audit_events {
        uuid id PK
        string entity_type "indexed with entity_id (0019)"
        uuid entity_id
        uuid contract_id FK "nullable"
        enum action
        uuid actor_user_id FK
        datetime occurred_at
        jsonb details
    }
    idempotency_keys {
        uuid id PK
        uuid actor_user_id FK
        string method
        string path
        string idempotency_key
        char request_hash
        datetime expires_at "purged daily (CC-14)"
    }
    notifications {
        uuid id PK
        uuid user_id FK
        uuid contract_id FK "nullable"
        string event_type
        string dedupe_key
        datetime read_at "nullable"
    }
    email_log {
        uuid id PK
        uuid to_user_id FK
        string subject
        uuid contract_id FK "nullable"
        string event_type
        string status "SIMULATED"
        string dedupe_key
    }
```

`contract_ref_counters` (migration `0012`, no ORM model) holds one row per year and gives gapless `NS-YYYY-nnnn`
references.

### Columns added after the initial schema

| Column | Migration | Purpose |
|---|---|---|
| `contracts.effective_date`, `contract_versions.is_signed` | `0005_workflow_and_status_guards` | Signing and activation rules (AC-10.23/10.24) |
| `contracts.version`, `suppliers.version`, `users.version`; table `idempotency_keys` | `0006_optimistic_locking_and_idempotency` | `If-Match` and `Idempotency-Key` ([ADR-0008](adr/0008-optimistic-locking-and-idempotency.md)) |
| `contracts.category`, `contracts.source_reference` | `0007_contract_category_and_source_reference` | Fixed category list; legacy SharePoint link ([ADR-0009](adr/0009-legacy-sharepoint-link-reference-only.md)) |
| `contracts.confidential`, `contracts.created_by_user_id` | `0008_contract_confidential_and_created_by` | Confidential contracts; creator counts as assigned ([ADR-0001](adr/0001-visibility-scoped-and-confidential.md)) |
| Tables `notifications`, `email_log`; audit actions `REMINDERS_RUN`, `NOTIFICATION_READ` | `0009_notifications_and_email_log` | In-app notifications and simulated email log ([ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md), CC-03) |
| Tables `renewal_cases`, `renewal_reviews`; renewal audit actions & event types | `0010_renewal_cases_and_reviews` | Renewal workflow & version-bound reviews ([ADR-0011](adr/0011-renewal-workflow-model.md), CC-04) |
| `renewal_cases.resubmit_note`, `proposed_value`, `proposed_currency`, `proposed_expiry_date`, `proposed_notice_period_days`, `returned_at_version_no` | `0011_renewal_amendment_terms` | Proposed amendment terms & version tracking on renewal resubmit (CC-04) |
| `renewal_reviews.due_date`, `renewal_cases.resubmit_count`, `last_return_reasons`; table `contract_ref_counters`; `RENEWAL_ESCALATED` | `0012_renewal_controls_and_ref_counter` | Reviewer due dates, resubmit controls, escalation event/audit, and gapless `NS-YYYY-nnnn` ref counter |
| Tables `review_cycles`, `review_steps`, `review_round_events`; `contracts.uplift`, `contracts.auto_renewal`; backfill `contract_approvals` & `renewal_cases`/`renewal_reviews`; drop legacy tables | `0013_unified_review_cycles` | Unified `ReviewCycle` workflow across initial approval, amendment, and renewal ([ADR-0012](adr/0012-unified-review-cycle.md), CC-06) |
| Supplier `status` values `ONBOARDING`, `BLOCKED`; `suppliers.risk_rating`, `risk_note`, `status_reason`, `status_changed_at`, `status_changed_by`; `CONTRACTS_EXPORTED` | `0014_supplier_lifecycle_and_risk` | Supplier lifecycle and risk ([ADR-0013](adr/0013-supplier-lifecycle-and-blocking-rules.md), CC-07) |
| Tables `documents`, `document_versions`, `document_files`, `document_texts`; `contract_versions.extraction_status`, `extraction_error` | `0015_documents_and_text_extraction` | Document management and text extraction ([ADR-0014](adr/0014-document-model-visibility-and-archive.md), CC-08) |
| Table `document_chunks` (`vector(384)` when `pgvector` is installed); `ingest_status`, `ingest_error` on both version tables | `0016_document_chunks_and_rag` | RAG chunks and embeddings ([ADR-0015](adr/0015-rag-retrieval-versions-and-citations.md), CC-10) |
| `FORCE ROW LEVEL SECURITY` on `document_chunks`, function `can_read_document_chunk` | `0017_document_chunks_rls` | Database-level visibility for RAG ([ADR-0016](adr/0016-document-chunks-row-level-security.md)) |
| Audit action `ASSISTANT_TURN` | `0018_assistant_turn_audit` | Assistant turns are audited ([ADR-0018](adr/0018-in-app-assistant-read-only-tools-and-routing.md), CC-11) |
| Indexes `ix_contracts_supplier_id`, `ix_audit_events_entity` (`entity_type, entity_id, occurred_at DESC`), built `CONCURRENTLY` | `0019_contract_supplier_and_audit_entity_indexes` | Supplier filters, Supplier 360, visibility joins and entity activity feeds (CC-15) |

## Enumerations

| Enum (Python) | Values |
|---|---|
| `UserRole` | PROCUREMENT, LEGAL, FINANCE, SECURITY, BUSINESS_OWNER, ADMIN |
| `ApproverRole` (review step role) | PROCUREMENT, LEGAL, FINANCE, SECURITY |
| `SupplierStatus` | ONBOARDING, ACTIVE, BLOCKED, INACTIVE ([ADR-0013](adr/0013-supplier-lifecycle-and-blocking-rules.md)) |
| `SupplierRisk` | LOW, MEDIUM, HIGH |
| `ContractStatus` | DRAFT, IN_REVIEW, APPROVED, SIGNED, ACTIVE, TERMINATED (Expired is **derived**: `expiry_date < today`) |
| `ContractType` | SERVICES, LICENCE, SLA, SUPPLY, OTHER |
| `ContractCategory` | IT_SERVICES, SOFTWARE, CLOUD_HOSTING, FACILITIES, CONSULTING, LOGISTICS, PRINTING, EQUIPMENT, OTHER (required on create; cannot be cleared) |
| `VersionStatus` | DRAFT, APPROVED, SUPERSEDED |
| `ReviewCyclePurpose` | INITIAL_APPROVAL, AMENDMENT, RENEWAL |
| `ReviewCycleStatus` | OPEN, IN_REVIEW, APPROVED, RETURNED, REJECTED |
| `ReviewStepStatus` | PENDING, IN_REVIEW, APPROVED, RETURNED, REJECTED, SKIPPED |
| `ReviewStepDecision` | APPROVE, RETURN, REJECT |
| `ReviewDecisionCategory` | PRICING, LEGAL_TERMS, SECURITY_COMPLIANCE, MISSING_INFORMATION, OTHER |
| `RenewalDecision` | RENEW, RENEGOTIATE, TERMINATE |
| `NoticeMethod` | EMAIL, LETTER, PORTAL |
| `DocumentOwnerType` | CONTRACT, SUPPLIER, LIBRARY |
| `DocumentType` | Contract: SOW, NDA, ANNEX, AMENDMENT_LETTER, CORRESPONDENCE, OTHER_CONTRACT · Supplier: ISO_CERTIFICATE, INSURANCE_CERTIFICATE, DATA_PROCESSING_AGREEMENT, FINANCIAL_STATEMENT, COMPANY_REGISTRATION, OTHER_SUPPLIER · Library: POLICY, CLAUSE_TEMPLATE, CONTRACT_TEMPLATE, DELEGATION_MATRIX |
| `DocumentStatus` | ACTIVE, ARCHIVED |
| `ExtractionStatus` | PENDING, EXTRACTED, NO_TEXT, FAILED |
| `DocumentSourceKind` | CONTRACT_VERSION, DOCUMENT_VERSION |
| `IngestStatus` | PENDING, INDEXED, FAILED, SKIPPED |
| `AuditAction` | Suppliers: SUPPLIER_CREATED, SUPPLIER_UPDATED, SUPPLIER_STATUS_CHANGED, SUPPLIER_RISK_UPDATED · Contracts: CONTRACT_CREATED, CONTRACT_UPDATED, CONTRACTS_EXPORTED, VERSION_UPLOADED, VERSION_APPROVED, SIGNED_COPY_UPLOADED, DOCUMENT_VIEWED · Reviews: REVIEW_CYCLE_CREATED, REVIEW_CYCLE_SUBMITTED, REVIEW_STEP_DECIDED, REVIEW_STEP_DELEGATED, REVIEW_CYCLE_RESUBMITTED, REVIEW_RENEWAL_DECIDED, REVIEW_NOTICE_RECORDED · Documents: DOCUMENT_CREATED, DOCUMENT_VERSION_UPLOADED, DOCUMENT_UPDATED, DOCUMENT_ARCHIVED, DOCUMENT_SEARCHED, TEXT_EXTRACTED · AI: RAG_QUERY, MCP_ACTION_CONFIRMED, ASSISTANT_TURN · Users and system: LOGIN, USER_CREATED, USER_UPDATED, PERMISSION_DENIED, REMINDERS_RUN, NOTIFICATION_READ · Legacy, kept in the database enum for old rows (no longer written): APPROVERS_ASSIGNED, APPROVAL_DECIDED, RENEWAL_STARTED, RENEWAL_REVIEWERS_ASSIGNED, RENEWAL_REVIEW_DECIDED, RENEWAL_RESUBMITTED, RENEWAL_RECOMMENDED, RENEWAL_DECIDED, RENEWAL_NOTICE_RECORDED, RENEWAL_ESCALATED, RENEWAL_CANCELLED |
| Notification `event_type` (VARCHAR + CHECK) | APPROVAL_ASSIGNED, CONTRACT_RETURNED, NOTICE_REMINDER_90, NOTICE_REMINDER_60, NOTICE_REMINDER_30, ESCALATION, RENEWAL_STARTED, RENEWAL_REVIEWERS_ASSIGNED, RENEWAL_RETURNED, RENEWAL_RESUBMITTED, RENEWAL_DECIDED, RENEWAL_NOTICE_RECORDED, RENEWAL_ESCALATED, REVIEW_CYCLE_SUBMITTED, REVIEW_DUE_SOON, REVIEW_STEP_DECIDED, REVIEW_STEP_DELEGATED, REVIEW_ESCALATED |
| `email_log.status` (VARCHAR + CHECK) | SIMULATED (only value in V1; real delivery statuses arrive with SMTP in V2) |

## Key constraints

- `users`: `UNIQUE (email)` plus functional unique index `uq_users_lower_email` on `lower(email)` (case-insensitive); `email` max 254 characters.
- `contracts.notice_deadline` is generated: `GENERATED ALWAYS AS (expiry_date - notice_period_days) STORED` (BR-1). Also stores `uplift` (`VARCHAR(100)`) and `auto_renewal` (`BOOLEAN NOT NULL DEFAULT false`).
- `contracts` checks: `expiry_date > start_date`; `effective_date IS NULL OR effective_date < expiry_date`; `notice_period_days >= 0`; `value IS NULL OR value >= 0`; `currency` matches `^[A-Z]{3}$`; `source_reference IS NULL OR source_reference ~ '^https://[^[:space:]]+$'`.
- `contract_versions`: `UNIQUE (contract_id, version_no)`, `version_no >= 1`, `size_bytes` 1 B–20 MB; partial unique index: at most one `APPROVED` version per contract (BR-10). Version numbers are assigned under `SELECT … FOR UPDATE` on the contract row (AC-9.7).
- `contract_version_files`: document bytes (`BYTEA`, 1 B–20 MB) separate from metadata, one row per version.
- `review_cycles`: partial unique index `uq_review_cycles_one_active_per_contract` allows at most one active (`OPEN`, `IN_REVIEW`, or `RETURNED`) cycle per contract; `round_no >= 1`, `current_round >= 1`, optimistic lock `version >= 1`.
- `review_steps`: `UNIQUE (cycle_id, reviewer_user_id)` and `UNIQUE (cycle_id, sequence)`; stores `due_date`, `checklist` (`JSONB`), `decision_category`, `decision_reason`, `owner_response`, `delegated_from_user_id`, `delegated_at`. Self-approval (BR-11) and Admin decisions (`403 ADMIN_CANNOT_APPROVE`) are enforced in `backend/app/reviews/service.py`.
- `review_round_events`: immutable round-by-round history (`cycle_id`, `round_no`, `event_type`, `actor_user_id`, `step_id`, `role`, `decision`, `decision_category`, `reason`, `owner_response`, `version_no`, `payload`).
- `suppliers`: `UNIQUE (lower(name), country)` and `UNIQUE (erp_reference)`.
- `idempotency_keys`: `UNIQUE (actor_user_id, method, path, idempotency_key)`; index on `expires_at` (24 h TTL); expired rows are deleted by the daily job (CC-14).
- `contracts.supplier_id` and `audit_events (entity_type, entity_id, occurred_at DESC)` are indexed since `0019` (PostgreSQL does not index foreign keys by itself).
- `audit_events`: append-only via trigger `trg_audit_events_append_only` (`BEFORE UPDATE OR DELETE`) and `northstar_app` role grants (`INSERT`/`SELECT` only).
- `notifications`: `UNIQUE (user_id, dedupe_key)`; index `(user_id, created_at DESC)`; `northstar_app` has `SELECT`/`INSERT`/`UPDATE` (mark read). `email_log`: `UNIQUE (to_user_id, dedupe_key)`; indexes `(created_at DESC)` and `(to_user_id, created_at DESC)`; append-only for `northstar_app` (`SELECT`/`INSERT`). Inserts use `ON CONFLICT DO NOTHING`, so reminder runs are idempotent.

## Derived values

### Visibility predicate (BR-7) – one SQL fragment used everywhere

`visibility_predicate(user)` in `backend/app/contracts/repository.py`:

```sql
-- :mode = VISIBILITY_MODE ('SCOPED' default, or 'ALL'), :uid = user id, :role = user role
( :role = 'ADMIN'
  OR (NOT c.confidential AND (:mode = 'ALL' OR :role = 'PROCUREMENT'))
  OR c.owner_user_id = :uid
  OR c.next_action_owner_id = :uid
  OR c.created_by_user_id = :uid
  OR EXISTS (SELECT 1 FROM review_steps rs
             JOIN review_cycles rc ON rc.id = rs.cycle_id
             WHERE rc.contract_id = c.id AND rs.reviewer_user_id = :uid) )
```

### Bucket and Awaiting me (BR-2 to BR-6, BR-12, CC-06 D1)

```sql
-- :today = current date in Europe/Luxembourg
CASE
  WHEN c.status = 'TERMINATED' OR c.expiry_date < :today        THEN 'EXPIRED'
  WHEN c.notice_deadline - :today <= 30                          THEN 'AT_RISK'
  WHEN c.notice_deadline - :today BETWEEN 31 AND 90              THEN 'DUE_SOON'
  ELSE NULL
END AS bucket,
EXISTS (SELECT 1 FROM review_steps rs
        JOIN review_cycles rc ON rc.id = rs.cycle_id
        WHERE rc.contract_id = c.id
          AND rc.status = 'IN_REVIEW'
          AND rs.reviewer_user_id = :uid
          AND rs.status = 'IN_REVIEW') AS awaiting_me
```

### Setup incomplete (resume)

A `DRAFT` or `IN_REVIEW` contract without at least one version **and** at least one `ReviewStep` row has
`setup_incomplete = true` (`sql_setup_incomplete_expr`); the UI shows "Setup incomplete" and **Continue setup**.

## Seed data (today = 28 Nov 2026)

Loaded by `backend/seed.py` (idempotent; adds C7 to an older seeded database). These tables must match the test
baseline in [03-Acceptance-Criteria.md](03-Acceptance-Criteria.md#test-baseline).

### Users

All seed users share the password set in `SEED_USER_PASSWORD` in `backend/.env` (demo only).

| Key | Name | Email | Role | Department |
|---|---|---|---|---|
| U1 | Meera Iyer | meera.iyer@northstar.test | PROCUREMENT | Procurement |
| U2 | Daniel Weber | daniel.weber@northstar.test | LEGAL | Legal |
| U3 | Sofia Marques | sofia.marques@northstar.test | FINANCE | Finance |
| U4 | Lucas Klein | lucas.klein@northstar.test | SECURITY | IT Security |
| U5 | Kavya Rao | kavya.rao@northstar.test | BUSINESS_OWNER | IT Operations |
| U6 | Tom Becker | tom.becker@northstar.test | BUSINESS_OWNER | Facilities |
| U7 | Admin | admin@northstar.test | ADMIN | IT |
| U8 | Nina Patel | nina.patel@northstar.test | LEGAL | Legal |

### Suppliers

All seed suppliers except SUP-0009 have an ERP reference that exists in `backend/data/erp_suppliers.json`.
SUP-0008 is added by the C8 step of the seed. The next generated code is `SUP-0010`.

| Code | Name | Country | Category | ERP reference | Status | Risk |
|---|---|---|---|---|---|---|
| SUP-0001 | Apex IT Services | LU | IT Services | ERP-VEND-10421 | ACTIVE | LOW |
| SUP-0002 | Orbit Logistics | BE | Logistics | ERP-VEND-10422 | ACTIVE | MEDIUM |
| SUP-0003 | Vertex Software | DE | Software | ERP-VEND-10423 | ACTIVE | LOW |
| SUP-0004 | Northwind Cloud | FR | Cloud Hosting | ERP-VEND-10424 | ACTIVE | MEDIUM |
| SUP-0005 | Meridian Facilities | LU | Facilities | ERP-VEND-10425 | **BLOCKED** | HIGH |
| SUP-0006 | Helix Print | LU | Printing | ERP-VEND-10426 | ACTIVE | LOW |
| SUP-0007 | Lexis Partners LLP | LU | Legal Advisory | ERP-VEND-10427 | ACTIVE | – |
| SUP-0008 | Apex IT Services Ltd | IE | IT Services | ERP-VEND-10428 | ACTIVE | – |
| SUP-0009 | Vanguard Consulting | LU | Consulting | – (unverified) | **ONBOARDING** | – |

### Contracts

The next generated reference is `NS-2026-0008`.

| Key | Ref | Title | Owner | Category | Status | Expiry | Notice | Notice deadline | Days | Bucket | Confidential | Legacy link |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 | NS-2026-0001 | Apex IT Services – Support Renewal | Kavya | IT_SERVICES | IN_REVIEW | 31 Mar 2027 | 60 | 30 Jan 2027 | 63 | Due soon | no | yes |
| C2 | NS-2026-0002 | Orbit Logistics – Courier SLA | Tom | LOGISTICS | IN_REVIEW | 31 Jan 2027 | 45 | 17 Dec 2026 | 19 | At risk | no | yes |
| C3 | NS-2026-0003 | Vertex Software – Licence Renewal | Kavya | SOFTWARE | IN_REVIEW | 21 May 2027 | 90 | 20 Feb 2027 | 84 | Due soon | no | yes |
| C4 | NS-2026-0004 | Northwind Cloud – Hosting Services | Kavya | CLOUD_HOSTING | IN_REVIEW | 4 Feb 2027 | 30 | 5 Jan 2027 | 38 | Due soon | no | yes |
| C5 | NS-2026-0005 | Meridian Facilities – Cleaning Services | Tom | FACILITIES | ACTIVE (effective 1 Oct 2025) | 30 Sep 2027 | 90 | 2 Jul 2027 | 216 | – | no | yes |
| C6 | NS-2026-0006 | Helix Print – Office Printing | Tom | PRINTING | ACTIVE (effective 16 Nov 2024) | 15 Nov 2026 | 30 | 16 Oct 2026 | – | Expired | no | no |
| C7 | NS-2026-0007 | Lexis Partners – Legal Advisory Retainer | Kavya | CONSULTING | IN_REVIEW | 30 Nov 2027 | 90 | 1 Sep 2027 | 277 | – | **yes** (created by Admin) | no |
| C8 | NS-2026-0008 | Apex IT Services – Managed Support 2025 | Kavya | IT_SERVICES | ACTIVE (effective 1 Feb 2025) | 31 Jan 2027 | 60 | 2 Dec 2026 | 4 | At risk | no | yes |

### Next actions

| Contract | Next action | Owner | Due |
|---|---|---|---|
| C1 | Finance pricing confirmation | Sofia Marques | 15 Dec 2026 |
| C2 | Renewal decision request to business owner | Meera Iyer | 5 Dec 2026 |
| C3 | Security assessment of new licence terms | Lucas Klein | 10 Jan 2027 |
| C4 | Finance budget check | Sofia Marques | 20 Dec 2026 |
| C5 | – (not set) | – | – |
| C6 | – (not set) | – | – |
| C7 | Legal partner review of advisory scope | Nina Patel | 15 Dec 2026 |
| C8 | Renewal decision due before notice deadline | Kavya Rao | 2 Dec 2026 |

### Review cycles

One cycle per contract, submitted 19 Nov 2026. Steps run in sequence; the reviewer is named in brackets, with the
due date for open steps.

| Contract | Purpose | Cycle | Step 1 | Step 2 | Step 3 | Step 4 |
|---|---|---|---|---|---|---|
| C1 | INITIAL_APPROVAL | IN_REVIEW | Procurement (Meera) APPROVED | Legal (Daniel) IN_REVIEW, 10 Dec | Finance (Sofia) PENDING, 15 Dec | – |
| C2 | AMENDMENT | IN_REVIEW | Procurement (Meera) IN_REVIEW, 3 Dec | Legal (Daniel) PENDING, 8 Dec | – | – |
| C3 | INITIAL_APPROVAL | IN_REVIEW | Procurement (Meera) IN_REVIEW, 18 Dec | Security (Lucas) PENDING, 10 Jan | – | – |
| C4 | INITIAL_APPROVAL | IN_REVIEW | Procurement (Meera) APPROVED | Finance (Sofia) IN_REVIEW, 20 Dec | – | – |
| C5 | INITIAL_APPROVAL | APPROVED | Procurement (Meera) APPROVED | Legal (Nina) APPROVED | Finance (Sofia) APPROVED | – |
| C6 | – | – | – | – | – | – |
| C7 | INITIAL_APPROVAL | IN_REVIEW | Legal (Nina) IN_REVIEW, 15 Dec | – | – | – |
| C8 | INITIAL_APPROVAL | APPROVED | Procurement (Meera) APPROVED | Legal (Daniel) APPROVED | Finance (Sofia) APPROVED | Security (Lucas) APPROVED |

### Versions

| Contract | Versions |
|---|---|
| C1 | v1 SUPERSEDED (2 Sep 2026), v2 SUPERSEDED (10 Oct 2026), v3 APPROVED (12 Nov 2026) – PDF |
| C2 | v1 APPROVED, v2 DRAFT – PDF |
| C3 | v1 DRAFT – DOCX (no approved version → "Not approved" warning) |
| C4 | v1 APPROVED – PDF |
| C5 | v1 APPROVED, `is_signed = true` – PDF |
| C6 | none (View source disabled) |
| C7 | v1 DRAFT – PDF |

### Resulting counts

The expected tile counts per user under `SCOPED` (default) and `ALL` are in
[03-Acceptance-Criteria.md §Test baseline](03-Acceptance-Criteria.md#test-baseline) and are asserted by
`backend/tests/test_auth_and_visibility.py` and `backend/tests/test_workspace_and_search.py`.


---

## CC-08 Document management and text extraction (`0015_documents_and_text_extraction.py`)

- `northstar.documents`: generic document metadata (`owner_type` `CONTRACT`|`SUPPLIER`|`LIBRARY`, `contract_id` NULL FK, `supplier_id` NULL FK, `doc_type`, `title`, `description`, `expiry_date`, `status` `ACTIVE`|`ARCHIVED`, `archived_reason`, `current_version_no`, `version`).
- `northstar.document_versions`: immutable version metadata (`document_id` FK, `version_no`, `file_name`, `mime_type`, `size_bytes`, `sha256`, `note`, `uploaded_by`, `uploaded_at`, `superseded_at`, `extraction_status`, `extraction_error`).
- `northstar.document_files`: immutable BYTEA content (`version_id` PK/FK, `content`).
- `northstar.document_texts`: extracted text segments (`source_kind` `CONTRACT_VERSION`|`DOCUMENT_VERSION`, `contract_version_id` NULL FK, `document_version_id` NULL FK, `page_no`, `section`, `text`, `extracted_at`) with `pg_trgm` GIN index `ix_document_texts_text_trgm`.
- `northstar.contract_versions`: added `extraction_status` and `extraction_error`.
- Seed (`seed.py`): 4 Library documents, 4 Supplier documents (Northwind Cloud ISO expiring in 20d, Meridian Facilities insurance expired 10d, Apex IT DPA, Vertex Software restricted financials), and 3 Contract attachments (C1 SOW 2 versions, C4 NDA, C7 confidential memo); `extract_all.py` extracts all 22 seeded versions (`EXTRACTED`).

---

## CC-10 Document chunks, pgvector, and Row-Level Security (`0016` & `0017`)

- `northstar.document_chunks`: chunked text segments (`id`, `document_text_id` FK → `document_texts` CASCADE, `source_kind`, `contract_version_id` NULL FK, `document_version_id` NULL FK, `chunk_strategy` `'structure_recursive'` | `'fixed'`, `chunk_index`, `page_no`, `section`, `text`, `embedding vector(384)` conditional on `pgvector`, `embedding_model`, `created_at`). Indexes: HNSW cosine `ix_document_chunks_embedding_hnsw` and `pg_trgm` GIN `ix_document_chunks_text_trgm`.
- `northstar.contract_versions` & `northstar.document_versions`: added `ingest_status` (`PENDING` | `INDEXED` | `FAILED` | `SKIPPED`) and `ingest_error`.
- Audit actions: `RAG_QUERY` and `MCP_ACTION_CONFIRMED`.
- Row-Level Security (`0017_document_chunks_rls.py`): `ENABLE` + `FORCE ROW LEVEL SECURITY` on `northstar.document_chunks`; `SELECT` policy calls `northstar.can_read_document_chunk(...)` using transaction-local `app.user_id` and `app.visibility_mode`.
