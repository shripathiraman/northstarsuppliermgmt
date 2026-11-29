# Data Model – Northstar Contract Workspace MVP1

PostgreSQL. All IDs are UUID. All timestamps are `timestamptz` (UTC). Dates are `date`.

## Entity–relationship diagram

```mermaid
erDiagram
    USERS ||--o{ CONTRACTS : "owns"
    SUPPLIERS ||--o{ CONTRACTS : "supplies"
    CONTRACTS ||--o{ CONTRACT_VERSIONS : "has versions"
    CONTRACT_VERSIONS ||--o| CONTRACT_VERSION_FILES : "stores bytes"
    CONTRACTS ||--o{ CONTRACT_APPROVALS : "has approvers"
    USERS ||--o{ CONTRACT_APPROVALS : "approves"
    USERS ||--o{ CONTRACT_VERSIONS : "uploads"
    USERS ||--o{ AUDIT_EVENTS : "acts"
    CONTRACTS ||--o{ AUDIT_EVENTS : "is subject of"

    USERS {
        uuid id PK
        string email UK
        string full_name
        string role "PROCUREMENT|LEGAL|FINANCE|SECURITY|BUSINESS_OWNER|ADMIN"
        string department
        string password_hash
        bool active
    }
    SUPPLIERS {
        uuid id PK
        string supplier_code UK "SUP-0001"
        string name
        string country "ISO alpha-2"
        string category
        string erp_reference UK "nullable"
        string contact_name
        string contact_email
        string status "ACTIVE|INACTIVE"
    }
    CONTRACTS {
        uuid id PK
        string contract_ref UK "NS-2026-0001"
        string title
        uuid supplier_id FK
        uuid owner_user_id FK
        string contract_type
        string status
        date start_date
        date effective_date "nullable"
        date expiry_date
        int notice_period_days
        date notice_deadline "calculated"
        numeric value
        string currency
        string next_action
        uuid next_action_owner_id FK
        date next_action_due
        string category "IT_SERVICES|SOFTWARE|CLOUD_HOSTING|FACILITIES|CONSULTING|LOGISTICS|PRINTING|EQUIPMENT|OTHER (nullable; required on create)"
        string source_reference "nullable, https link (SharePoint), max 500"
    }
    CONTRACT_VERSIONS {
        uuid id PK
        uuid contract_id FK
        int version_no "unique per contract"
        string version_status "DRAFT|APPROVED|SUPERSEDED"
        bool is_signed "default false"
        string file_name
        string mime_type
        bigint size_bytes
        string sha256
        string note "nullable"
        uuid uploaded_by FK
        timestamptz uploaded_at
    }
    CONTRACT_VERSION_FILES {
        uuid version_id PK,FK
        bytea content "1B..20MB"
        timestamptz created_at
    }
    CONTRACT_APPROVALS {
        uuid id PK
        uuid contract_id FK
        uuid approver_user_id FK
        string approver_role
        int sequence
        string status "PENDING|IN_REVIEW|DONE|RETURNED"
        date due_date
    }
    AUDIT_EVENTS {
        uuid id PK
        string entity_type
        uuid entity_id
        uuid contract_id "nullable"
        string action
        uuid actor_user_id FK
        timestamptz occurred_at
        jsonb details
    }
```

## Enumerations

| Enum | Values |
|---|---|
| `user_role` | PROCUREMENT, LEGAL, FINANCE, SECURITY, BUSINESS_OWNER, ADMIN |
| `supplier_status` | ACTIVE, INACTIVE |
| `contract_status` | DRAFT, IN_REVIEW, APPROVED, SIGNED, ACTIVE, TERMINATED (Expired is **derived**: expiry_date < today) |
| `contract_type` | SERVICES, LICENCE, SLA, SUPPLY, OTHER |
| `version_status` | DRAFT, APPROVED, SUPERSEDED |
| `approval_status` | PENDING, IN_REVIEW, DONE, RETURNED |
| `audit_action` | SUPPLIER_CREATED, SUPPLIER_UPDATED, CONTRACT_CREATED, CONTRACT_UPDATED, VERSION_UPLOADED, APPROVERS_ASSIGNED, DOCUMENT_VIEWED, LOGIN, USER_CREATED, USER_UPDATED, PERMISSION_DENIED, APPROVAL_DECIDED, VERSION_APPROVED, SIGNED_COPY_UPLOADED |

## Key constraints

- `users`: `UNIQUE (email)` plus functional unique index `uq_users_lower_email` on `lower(email)` (`0003_user_management.py`) for case-insensitive uniqueness; `email` max 254 chars.
- `contracts.notice_deadline` is a generated column: `GENERATED ALWAYS AS (expiry_date - notice_period_days) STORED` (BR-1).
- `CHECK (expiry_date > start_date)`, `CHECK (notice_period_days >= 0)`, `CHECK (effective_date IS NULL OR effective_date < expiry_date)` (`0005_workflow_and_status_guards.py`).
- `UNIQUE (contract_id, version_no)` on versions. The version number is assigned with `SELECT … FOR UPDATE` on the contract row, so concurrent uploads get distinct numbers (AC-9.7).
- `UNIQUE (contract_id) WHERE version_status = 'APPROVED'`, a partial index: at most one approved version per contract (BR-10).
- `UNIQUE (contract_id, approver_user_id)` on approvals (AC-10.4).
- No self-approval (BR-11) is enforced in the service layer. A trigger is optional.
- Suppliers: `UNIQUE (lower(name), country)` and `UNIQUE (erp_reference)`.
- `audit_events`: append-only via PostgreSQL trigger `trg_audit_events_append_only` (`BEFORE UPDATE OR DELETE`) and `northstar_app` role grants (`INSERT`/`SELECT` only, AC-X.2).
- `contract_version_files`: stores document bytes (`BYTEA`, `CHECK (octet_length(content) > 0 AND octet_length(content) <= 20971520)`) separately from `contract_versions` metadata; the application DB role has INSERT/SELECT only.
- Indexes: `contracts(notice_deadline)`, `contracts(owner_user_id)`, `contract_approvals(approver_user_id, status)`, plus trigram indexes on `contracts.title` and `suppliers.name` for search.

## Visibility predicate (BR-7) – one SQL fragment used everywhere

```sql
-- :mode = settings.VISIBILITY_MODE ('SCOPED' by default, or 'ALL'), :uid = user id, :role = user role
( :role = 'ADMIN'
  OR (NOT c.confidential AND (:mode = 'ALL' OR :role = 'PROCUREMENT'))
  OR c.owner_user_id = :uid
  OR c.next_action_owner_id = :uid
  OR c.created_by_user_id = :uid
  OR EXISTS (SELECT 1 FROM contract_approvals a
             WHERE a.contract_id = c.id AND a.approver_user_id = :uid) )
```

## Bucket expression (BR-2 to BR-6, BR-12)

```sql
-- :today = current date in Europe/Luxembourg
CASE
  WHEN c.status = 'TERMINATED' OR c.expiry_date < :today        THEN 'EXPIRED'
  WHEN c.notice_deadline - :today <= 30                          THEN 'AT_RISK'
  WHEN c.notice_deadline - :today BETWEEN 31 AND 90              THEN 'DUE_SOON'
  ELSE NULL
END AS bucket,
EXISTS (SELECT 1 FROM contract_approvals a
        WHERE a.contract_id = c.id AND a.approver_user_id = :uid
          AND a.status IN ('PENDING','IN_REVIEW')) AS awaiting_me
```

## Seed data (today = 28 Nov 2026)

### Users (password for all: `Northstar#2026` – demo only)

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

| Code | Name | Country | Category |
|---|---|---|---|
| SUP-0001 | Apex IT Services | LU | IT Services |
| SUP-0002 | Orbit Logistics | BE | Logistics |
| SUP-0003 | Vertex Software | DE | Software |
| SUP-0004 | Northwind Cloud | FR | Cloud Hosting |
| SUP-0005 | Meridian Facilities | LU | Facilities |
| SUP-0006 | Helix Print | LU | Printing |
| SUP-0007 | Lexis Partners LLP | LU | Legal Advisory |

### Contracts

| Key | Ref | Title | Owner | Expiry | Notice (days) | Notice deadline | Days | Bucket | Status |
|---|---|---|---|---|---|---|---|---|---|
| C1 | NS-2026-0001 | Apex IT Services – Support Renewal | Kavya | 31 Mar 2027 | 60 | 30 Jan 2027 | 63 | Due soon | IN_REVIEW |
| C2 | NS-2026-0002 | Orbit Logistics – Courier SLA | Tom | 31 Jan 2027 | 45 | 17 Dec 2026 | 19 | At risk | IN_REVIEW |
| C3 | NS-2026-0003 | Vertex Software – Licence Renewal | Kavya | 21 May 2027 | 90 | 20 Feb 2027 | 84 | Due soon | IN_REVIEW |
| C4 | NS-2026-0004 | Northwind Cloud – Hosting Services | Kavya | 4 Feb 2027 | 30 | 5 Jan 2027 | 38 | Due soon | IN_REVIEW |
| C5 | NS-2026-0005 | Meridian Facilities – Cleaning Services | Tom | 30 Sep 2027 | 90 | 2 Jul 2027 | 216 | – | ACTIVE |
| C6 | NS-2026-0006 | Helix Print – Office Printing | Tom | 15 Nov 2026 | 30 | 16 Oct 2026 | – | Expired | ACTIVE |
| C7 | NS-2026-0007 | Lexis Partners – Legal Advisory Retainer (confidential) | Kavya | 30 Nov 2027 | 90 | 1 Sep 2027 | 277 | – | IN_REVIEW |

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

### Approvals

| Contract | Procurement (Meera) | Legal (Daniel) | Finance (Sofia) | Security (Lucas) |
|---|---|---|---|---|
| C1 | DONE | IN_REVIEW | PENDING | – |
| C2 | PENDING | PENDING | – | – |
| C3 | PENDING | – | – | PENDING |
| C4 | DONE | – | PENDING | – |
| C5 | DONE | – | DONE | – |
| C6 | – | – | – | – |
| C7 | – | PENDING (Nina) | – | – | – |

### Versions

| Contract | Versions |
|---|---|
| C1 | v1 SUPERSEDED (2 Sep 2026), v2 SUPERSEDED (10 Oct 2026), v3 APPROVED (12 Nov 2026) – PDF |
| C2 | v1 APPROVED, v2 DRAFT – PDF |
| C3 | v1 DRAFT – DOCX (no approved version → "Not approved" warning) |
| C4 | v1 APPROVED – PDF |
| C5 | v1 APPROVED (`is_signed = true`) – PDF |
| C6 | none (View source disabled) |
| C7 | v1 DRAFT – PDF |

### Resulting counts under VISIBILITY_MODE=SCOPED

`VISIBILITY_MODE=SCOPED` is enabled by default across the 7 seed contracts (`C1`–`C6` plus confidential `C7`). See `03-Acceptance-Criteria.md`.

| User | Visible | Due soon | Awaiting me | At risk |
|---|---|---|---|---|
| Meera (Procurement) | C1–C6 (C7 hidden as confidential) | 3 (C1, C3, C4) | 2 (C2, C3) | 1 (C2) |
| Daniel (Legal) | C1, C2 | 1 | 2 | 1 |
| Sofia (Finance) | C1, C4, C5 | 2 | 2 | 0 |
| Lucas (Security) | C3 | 1 | 1 | 0 |
| Kavya (Owner) | C1, C3, C4, C7 | 3 | 0 | 0 |
| Tom (Owner) | C2, C5, C6 | 0 | 0 | 1 |
| Nina (Legal) | C7 | 0 | 1 | 0 |
| Admin (Admin) | C1–C7 (all) | 3 | 0 | 1 |
