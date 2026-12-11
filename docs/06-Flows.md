# Flows – Northstar Contract Workspace

All diagrams are Mermaid and render on GitHub. Business rules (BR-n) are in [01-PRD.md](01-PRD.md); decisions in
[adr/](adr/).

| Flow | Topic |
|---|---|
| F1 | MVP1 at a glance |
| F2 | User journey in the workspace |
| F3 | Which tile a contract falls into |
| F4 | Registering data through the API |
| F5 | Authorization barrier |
| F6 | Where MVP1 sits in the Northstar journey |
| F7 | Edit contract with review reset and `AMENDMENT_REQUIRED` |
| F8 | Resume an unfinished contract and Back |
| F9 | Duplicate check (visibility-safe) |
| F10 | ERP supplier lookup incl. outage |
| F11 | Confidential access decision |
| F12 | Notifications, reminders and escalation (CC-03) |
| F13 | Renewal workflow (CC-04, superseded by F14) |
| F14 | Unified ReviewCycle workflow (CC-06) |
| – | Document upload, extraction and compliance reminders (CC-08) |
| F15 | Supplier lifecycle and blocking (CC-07) |
| F16 | Clause question with citations: RAG and MCP (CC-10) |
| F17 | Northstar Assistant turn (CC-11, CC-13) |
| F18 | Daily job: reminders and housekeeping (CC-14) |

## F1. MVP1 at a glance – how data gets in and how users see it

```mermaid
flowchart LR
    subgraph REG["Maintenance & administration (UI + Swagger / Postman)"]
        P1["Procurement / Admin"] --> S1["Suppliers<br/>POST/PATCH /suppliers"]
        P1 --> ERP["ERP lookup (simulated)<br/>GET /erp/suppliers"]
        P1 --> S2["Contract wizard<br/>duplicate check · POST /contracts"]
        P1 --> S6["Edit contract<br/>PATCH /contracts/{id}"]
        P1 --> S3["Upload version<br/>POST /contracts/{id}/versions"]
        P1 --> S4["Manage approvers<br/>PUT /contracts/{id}/approvers"]
        AP1["Assigned approvers (API)"] --> S5["Decision DONE / RETURNED<br/>POST /approvers/decision"]
        AD["Admin only"] --> U1["Users<br/>POST/PATCH /admin/users"]
    end
    subgraph CORE["FastAPI – one authorization layer"]
        AUTH{"Signed in?<br/>Role · visibility · confidential (BR-7)<br/>If-Match · Idempotency-Key"}
    end
    DB[("PostgreSQL (northstar)<br/>users · suppliers · contracts · versions<br/>version_files · approvals · audit · idempotency_keys")]
    MOCK[["Mock ERP adapter<br/>erp_suppliers.json"]]
    S1 --> AUTH
    ERP --> AUTH
    S2 --> AUTH
    S6 --> AUTH
    S3 --> AUTH
    S4 --> AUTH
    S5 --> AUTH
    U1 --> AUTH
    AUTH --> DB
    AUTH --> MOCK
    subgraph UI["Contract Workspace (React)"]
        W1["Status tiles<br/>Due soon · Awaiting me · At risk"]
        W2["Contract list + search"]
        W3["Contract detail<br/>Edit · Upload new version · Manage approvers · Continue setup"]
        W4["View source"]
    end
    U["Procurement / Legal / Finance /<br/>Security / Business owner / Admin"] --> UI
    UI --> AUTH
```

## F2. User journey in the workspace

```mermaid
flowchart TD
    A([User opens Northstar]) --> B[Sign in]
    B -->|invalid| B1[/"Email or password is incorrect"/] --> B
    B -->|valid| C[Workspace loads<br/>tiles + list of VISIBLE contracts]
    C --> D{What does the user do?}
    D -->|Click a tile| E[List filtered to Due soon / Awaiting me / At risk]
    D -->|Type in search ≥ 2 chars| F[List filtered by ref / title / supplier]
    D -->|Pick from list| G
    E --> G[Select a contract]
    F --> F1{Any match?}
    F1 -->|No| F2[/"No contracts match – Clear search"/] --> C
    F1 -->|Yes| G
    G --> H[Detail panel<br/>owner · expiry · notice deadline · status<br/>next action · approvals · activity]
    H --> P{Procurement or Admin?}
    P -->|Yes| PA[Edit · Upload new version · Manage approvers<br/>Continue setup if setup incomplete – F7, F8]
    P -->|No| I
    H --> I{View source?}
    I -->|No document| I1[/"Button disabled – No document uploaded"/]
    I -->|Yes| J[Viewer opens current version<br/>approved, or draft with warning]
    J --> K{Choose earlier version?}
    K -->|Yes| L[Open older version<br/>'Superseded' banner]
    K -->|No| M([User knows owner, next step, deadline<br/>and has read the right version])
    L --> M
```

## F3. Which tile does a contract fall into? (BR-2 to BR-6, BR-12)

```mermaid
flowchart TD
    A([Contract visible to user]) --> B{Status = TERMINATED<br/>or expiry date < today?}
    B -->|Yes| X[Expired – no bucket<br/>listed last]
    B -->|No| C["days = notice deadline − today<br/>(notice deadline = expiry − notice period)"]
    C --> D{days ≤ 30?<br/>incl. negative = deadline passed}
    D -->|Yes| R[AT RISK]
    D -->|No| E{31 ≤ days ≤ 90?}
    E -->|Yes| S[DUE SOON]
    E -->|No| N[No bucket]
    A --> F{"Has an approval assigned to ME<br/>with status PENDING or IN_REVIEW?"}
    F -->|Yes| W[AWAITING ME<br/>independent – can combine with<br/>At risk or Due soon]
    F -->|No| W0[Not awaiting me]
```

## F4. Registering data through the API (Postman sequence)

```mermaid
sequenceDiagram
    actor P as Procurement (Postman)
    participant API as FastAPI
    participant DB as PostgreSQL
    P->>API: POST /auth/login
    API-->>P: 200 JWT
    P->>API: POST /suppliers {name, country, category, erp_reference?}<br/>Idempotency-Key
    API->>API: ERP reference exists? name + country match ERP?
    API->>DB: check duplicate (name+country, ERP ref)
    API->>DB: insert supplier + audit
    API-->>P: 201 SUP-0008, ETag "1"
    P->>API: GET /contracts/duplicate-check?supplier_id=…
    API-->>P: 200 [possible duplicates] (warning only)
    P->>API: POST /contracts {supplier, owner, dates, notice, category, duplicate_acknowledged}<br/>Idempotency-Key
    API->>API: validate dates, supplier ACTIVE, owner exists
    API->>DB: insert contract (notice_deadline generated) + audit
    API-->>P: 201 NS-2026-0008, ETag "1"
    P->>API: POST /contracts/{id}/versions (file, DRAFT)<br/>If-Match "1"
    API->>API: type (PDF/DOCX), size ≤ 20 MB, sha256
    API->>DB: next version_no, reset completed reviews if any, store BYTEA + audit
    API-->>P: 201 v1 DRAFT
    P->>API: PUT /contracts/{id}/approvers [...]<br/>If-Match "2"
    API->>API: no self-approval, no duplicates, decided approvers kept
    API->>DB: diff-update approvals + full diff audit
    API-->>P: 200
    Note over P,DB: Assigned reviewers submit POST /approvers/decision (DONE/RETURNED);<br/>all DONE promotes DRAFT → APPROVED and contract → APPROVED
```

## F5. Every request goes through the same authorization barrier

```mermaid
flowchart TD
    A([Request]) --> B{Bearer token valid,<br/>not expired, user active?}
    B -->|No| B1[401 UNAUTHORIZED]
    B -->|Yes| C{Request type?}
    C -->|Admin route /admin/users| DA{Role = ADMIN?}
    DA -->|No| D1[403 FORBIDDEN<br/>audited PERMISSION_DENIED]
    DA -->|Yes| E
    C -->|Approval decision| AP{Contract visible<br/>and user assigned approver?}
    AP -->|Not visible| H1
    AP -->|Not assigned| D1
    AP -->|Yes| E
    C -->|Write POST / PATCH / PUT| D{Role = PROCUREMENT or ADMIN?}
    D -->|No| D1
    D -->|Yes| V{Contract-specific?}
    V -->|Yes| H
    V -->|No| E
    E{If-Match present and current?<br/>business rules valid?}
    E -->|No If-Match| E0[428 IF_MATCH_REQUIRED]
    E -->|Stale| E4[409 STALE_*_VERSION]
    E -->|Rule broken| E2[422 / 409 / 403 with error code]
    E -->|Yes| E3[Write + audit event] --> OK[2xx]
    C -->|Read| F{Contract-specific?}
    F -->|No – list / summary / search| G[Apply visibility_predicate<br/>to the query – F11] --> OK
    F -->|Yes| H{Visible to user? – F11}
    H -->|No| H1[404 CONTRACT_NOT_FOUND<br/>existence not revealed · audited PERMISSION_DENIED]
    H -->|Yes, write| E
    H -->|Yes, read| I[Return data<br/>file views are audited] --> OK
```

## F6. Where MVP1 sits in the full Northstar journey

```mermaid
flowchart LR
    R[Request] --> RV[Review] --> AP[Approve] --> SG[Sign] --> MG[Manage<br/>dates + obligations] --> RN[Renew / Exit]
    MVP1["MVP1 – Contract Workspace + maintenance<br/>status, owner, dates, approved version,<br/>edit, versions, approvers"]:::mvp -.-> R
    MVP1 -.-> RV
    MVP1 -.-> MG
    MVP2["MVP2 – Review UI & Renewal<br/>workflow, alerts"]:::next -.-> AP
    MVP2 -.-> RN
    MVP3["MVP3 – RAG + MCP<br/>clause search, Q&A with citation"]:::next -.-> MG
    classDef mvp fill:#0b6e4f,color:#fff,stroke:#0b6e4f
    classDef next fill:#e8eef7,color:#333,stroke:#9aa9c2,stroke-dasharray: 4 3
```

## F7. Edit contract – review reset and `AMENDMENT_REQUIRED`

[ADR-0002](adr/0002-edit-rules-after-approval.md), [ADR-0003](adr/0003-effective-date-editable-after-approval.md),
[ADR-0004](adr/0004-confidential-unset-admin-only.md). ACs AC-8.35–8.49.

```mermaid
flowchart TD
    A([Procurement / Admin clicks Edit]) --> B[Edit dialog pre-filled<br/>APPROVED+: dates / value / currency read-only<br/>'Approved – change through an amendment']
    B --> C[User changes fields] --> D{DRAFT / IN_REVIEW and a date or<br/>commercial field changed and<br/>N reviews are DONE / RETURNED?}
    D -->|Yes| D1[/"Saving resets N completed reviews to Pending." Confirm / Cancel/]
    D1 -->|Cancel| B
    D1 -->|Confirm| E
    D -->|No| E[PATCH changed fields only<br/>If-Match + Idempotency-Key]
    E --> F{Server checks}
    F -->|Stale version| F1[409 → 'Changed by someone else – Reload'<br/>typed values kept]
    F -->|APPROVED+ and locked field changed| F2[422 AMENDMENT_REQUIRED<br/>nothing saved]
    F -->|Non-Admin unticks Confidential| F3[403 CONFIDENTIAL_UNSET_ADMIN_ONLY<br/>audited PERMISSION_DENIED]
    F -->|New owner is an approver| F4[422 SELF_APPROVAL_NOT_ALLOWED]
    F -->|OK| G[Save · version + 1<br/>DRAFT/IN_REVIEW + reset field → DONE/RETURNED → PENDING]
    G --> H[Audit CONTRACT_UPDATED<br/>changed_fields · reset_approvals · confidential]
    H --> I([Dialog closes · detail, list, tiles, activity refresh])
```

## F8. Resume an unfinished contract and Back

ACs AC-8.50–8.51, AC-8.58–8.62 (resume and Back).

```mermaid
flowchart TD
    A([Wizard step 1 saved<br/>POST /contracts]) --> W{Still in the same<br/>wizard session?}
    W -->|Yes, on step 2| B1[Back → step 1 with saved values]
    B1 -->|Save changes & Continue| P[PATCH /contracts/{id} with If-Match<br/>never a second POST]
    P --> S2a[Step 2]
    W -->|User leaves before step 2 or 3 is done| C[Contract is DRAFT / IN_REVIEW<br/>without a version or without approvers<br/>→ setup_incomplete = true]
    C --> D[List and detail show 'Setup incomplete' badge]
    D --> E[Procurement / Admin clicks Continue setup]
    E --> F{Has a current version?}
    F -->|No| S2[Wizard opens at step 2<br/>no Back to step 1 – details change via Edit]
    F -->|Yes| S3[Wizard opens at step 3<br/>existing approvers pre-filled]
    S3 -->|Back| S2
    S2 --> S3 --> Z([Setup complete])
    S2a --> S3
```

## F9. Duplicate check (visibility-safe)

[ADR-0005](adr/0005-duplicate-warning-not-block.md). ACs AC-8.52–8.57, AC-8.63–8.64.

```mermaid
sequenceDiagram
    actor P as Procurement (wizard step 1)
    participant UI as React wizard
    participant API as FastAPI
    participant DB as PostgreSQL
    P->>UI: choose supplier, type, title
    UI->>API: GET /contracts/duplicate-check?supplier_id&contract_type&title
    API->>DB: same supplier AND (same type OR title similarity > 0.4)<br/>AND not TERMINATED AND expiry ≥ today<br/>AND visibility_predicate(user)
    Note over API,DB: Confidential contracts the user cannot see<br/>are never returned or counted
    DB-->>API: 0..10 candidates
    API-->>UI: 200 [candidates]
    alt candidates found
        UI-->>P: Warning banner with refs and titles
        P->>UI: tick "This is not a duplicate"
        UI->>API: POST /contracts {…, duplicate_acknowledged: true}
        API->>DB: insert + audit CONTRACT_CREATED {duplicate_acknowledged: true}
    else none
        UI->>API: POST /contracts {…}
    end
    API-->>UI: 201
```

## F10. ERP supplier lookup incl. outage

[ADR-0006](adr/0006-erp-optional-simulated-master.md). ACs AC-7.22–7.31.

```mermaid
flowchart TD
    A([Procurement opens New supplier]) --> B[Look up in ERP – simulated<br/>type name or ERP reference]
    B --> C[GET /erp/suppliers?q=]
    C --> D{ERP_MOCK_FAIL?}
    D -->|true| E[503 ERP_UNAVAILABLE] --> E1[/"ERP unavailable – Retry" · manual entry still possible/]
    E1 -->|Retry| C
    E1 -->|Enter manually| M
    D -->|false| F[Results · already registered ones disabled<br/>'Already registered as SUP-nnnn']
    F --> G[Select record → form filled<br/>'From ERP (simulated)']
    G --> H[POST /suppliers with erp_reference]
    M[Manual form, no ERP reference] --> H2[POST /suppliers]
    H --> V{ERP reference exists?<br/>name + country match?}
    V -->|Not found| V1[422 ERP_REFERENCE_NOT_FOUND]
    V -->|Mismatch| V2[422 ERP_DATA_MISMATCH<br/>message shows ERP values]
    V -->|OK| OK1([Supplier created · erp_verified = true])
    H2 --> OK2([Supplier created · erp_verified = false<br/>'Unverified' badge in Suppliers table])
```

## F11. Confidential access decision

[ADR-0001](adr/0001-visibility-scoped-and-confidential.md). ACs AC-1.4–1.6, AC-1.13–1.18.

```mermaid
flowchart TD
    A([User asks for a contract<br/>list · search · detail · file · write]) --> B{Role = ADMIN?}
    B -->|Yes| OK([Visible])
    B -->|No| C{"Assigned?<br/>owner · next-action owner ·<br/>approver · creator"}
    C -->|Yes| OK
    C -->|No| D{Contract confidential?}
    D -->|Yes| NO([Not visible – in both modes,<br/>Procurement included])
    D -->|No| E{VISIBILITY_MODE = ALL<br/>or role = PROCUREMENT?}
    E -->|Yes| OK
    E -->|No| NO
    NO --> F[Lists / search / counts: omitted<br/>Direct ID: 404 CONTRACT_NOT_FOUND + PERMISSION_DENIED audit]
```

## F12. Notifications, reminders and escalation (CC-03)

[ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md). ACs AC-12.1–12.9. Every "notify" writes an
in-app row (`notifications`) and a `SIMULATED` row (`email_log`) in the same transaction; both skip silently when
`(recipient, dedupe_key)` already exists.

```mermaid
flowchart TD
    subgraph Events["Domain events (inside the write transaction)"]
        E1[PUT /contracts/id/approvers<br/>adds approver with PENDING] --> N1[Notify approver<br/>APPROVAL_ASSIGNED]
        E2[POST …/approvers/decision<br/>RETURNED] --> N2[Notify contract owner<br/>CONTRACT_RETURNED + note]
    end

    subgraph Runner["POST /notifications/run-reminders (Procurement / Admin)"]
        R0([today = Europe/Luxembourg]) --> R1[Non-expired contracts with<br/>0–90 days to notice deadline]
        R1 --> R2{Tightest threshold<br/>crossed: 30 / 60 / 90}
        R2 --> R3[Notify owner + next-action owner<br/>NOTICE_REMINDER_n<br/>key: contract + notice_deadline]
        R0 --> M{Monday?}
        M -->|No| DONE
        M -->|Yes| R4[For each active Procurement / Admin user:<br/>visible contracts that are At risk<br/>or have an overdue review]
        R4 --> R5[Notify ESCALATION<br/>key: contract + ISO week]
        R3 --> DONE([Audit REMINDERS_RUN<br/>return summary counts])
        R5 --> DONE
    end

    N1 --> UI
    N2 --> UI
    R3 --> UI
    R5 --> UI
    UI["Header bell: unread badge, list,<br/>open contract, Mark as read (If-Match), Mark all as read<br/>Email log page: own emails / Admin all visible"]
```

## F13. Renewal workflow and version-bound review (CC-04 — Superseded by F14)

*(Superseded by F14 / ADR-0012 in CC-06.)*

```mermaid
flowchart TD
    A[Reminder / At-risk contract C8] --> B[POST /contracts/id/renewals<br/>Owner, Procurement, or Admin -> OPEN]
    B --> C[PUT /renewals/id/reviewers<br/>Procurement/Admin assigns >=1 Finance/Legal -> IN_REVIEW]
    C --> D[Reviewer opens Review panel<br/>expected_version_id + If-Match]
    D -->|RETURNED + mandatory reason R2| E[Case moves to OPEN<br/>Owner + starter notified]
    E --> F[POST /renewals/id/resubmit B2<br/>Rebinds current version -> IN_REVIEW]
    F --> D
    D -->|All reviews DONE| G[POST /renewals/id/recommendation<br/>Contract owner recommends]
    G --> H[POST /renewals/id/decision R1/B3<br/>Procurement/Admin non-reviewer/non-recommender -> DECIDED]
    H -->|RENEW| I[expiry_date + notice_period updated]
    H -->|RENEGOTIATE| J[Case closed; next action upload new draft]
    H -->|TERMINATE| K[Next action Send termination notice]
    K --> L[POST /renewals/id/notice<br/>On-time/Late flag -> contract TERMINATED]
```

## F14. Unified ReviewCycle workflow (CC-06, ADR-0012)

```mermaid
flowchart TD
    A["Open cycle (OPEN)<br/>POST /review-cycles<br/>INITIAL_APPROVAL | AMENDMENT | RENEWAL"] --> B["Assign sequential steps<br/>PUT /review-cycles/{id}/steps<br/>Legal + Finance (>100k) + Security (IT/Cloud/SW)"]
    B --> C{"Entry gate ready?<br/>doc + roles + future due dates < notice"}
    C -->|No| B
    C -->|Yes: Submit for review| D["IN_REVIEW<br/>Step 1 IN_REVIEW (Awaiting me + email)<br/>Steps 2..N PENDING"]
    D -->|APPROVE step k| E{More pending steps?}
    E -->|Yes| F["Advance step k+1 -> IN_REVIEW<br/>Notify next reviewer"]
    F --> D
    E -->|No: All approved| G["APPROVED + version APPROVED"]
    G -->|Initial: signed copy uploaded| H["Contract -> ACTIVE (effective_date = today)"]
    G -->|Amendment| I["Proposed terms applied to ACTIVE contract"]
    G -->|Renewal| J["Non-reviewer Owner/Procurement<br/>RENEW | RENEGOTIATE | TERMINATE + Notice proof"]
    D -->|RETURN + category + reason| K["RETURNED<br/>Owner notified"]
    K -->|"Resubmit (new version OR owner_response)"| L["Round + 1 · Selective re-review<br/>(returning + affected roles only)"]
    L --> D
    D -->|REJECT + category + reason| M["REJECTED (cycle closed; Initial -> DRAFT)"]
```


---

## CC-08 Document upload → extraction & compliance reminder flows

```mermaid
flowchart LR
    U[User uploads PDF/DOCX] --> V[Validate magic bytes, size, SHA-256 & duplicate]
    V --> DB[(Commit Document + Version + File)]
    DB --> BG[Background task: extract_and_store_version]
    BG -->|Text found| EX[Store segments in document_texts -> EXTRACTED]
    BG -->|Empty PDF| NT[Set NO_TEXT]
    BG -->|Error| FL[Set FAILED + error, audit TEXT_EXTRACTED]
```

```mermaid
flowchart LR
    JOB[POST /notifications/run-reminders] --> Q[Query ACTIVE supplier compliance docs <= today + 60d]
    Q -->|days <= 0| E0[COMPLIANCE_EXPIRED to active Procurement]
    Q -->|1..30d| E30[COMPLIANCE_EXPIRING 30d to active Procurement]
    Q -->|31..60d| E60[COMPLIANCE_EXPIRING 60d to active Procurement]
    E0 --> D[Dedupe per user + doc + milestone + expiry_date]
    E30 --> D
    E60 --> D
```

---

## F15. Supplier lifecycle and blocking (CC-07, ADR-0013)

```mermaid
stateDiagram-v2
    [*] --> ONBOARDING: created without verified ERP reference
    [*] --> ACTIVE: created with verified ERP reference
    ONBOARDING --> ACTIVE: Approve (Procurement / Admin)
    ACTIVE --> BLOCKED: Block + reason
    BLOCKED --> ACTIVE: Unblock + reason
    ACTIVE --> INACTIVE: Deactivate + reason<br/>refused with 409 if it has live contracts
    INACTIVE --> ACTIVE: Reactivate + reason
    note right of BLOCKED
        No new contract (422 SUPPLIER_INACTIVE)
        No AMENDMENT or RENEWAL cycle, no RENEW (422 SUPPLIER_BLOCKED)
        RENEGOTIATE and TERMINATE stay allowed
    end note
```

Every transition is audited as `SUPPLIER_STATUS_CHANGED`. Only `ACTIVE` suppliers receive new contracts.

## F16. Clause question with citations: RAG and MCP (CC-10, ADR-0015 to ADR-0017)

```mermaid
flowchart TD
    Q["Question<br/>POST /rag/query (MCP: search_contract_documents)"] --> L{"enforce_llm_quota<br/>10/min, 200/day per user"}
    L -->|over| R429["429 RATE_LIMITED + Retry-After"]
    L -->|ok| S["validate_scope: contract / supplier visible?<br/>else 404"]
    S --> RLS["SET LOCAL app.user_id, app.visibility_mode<br/>FORCE RLS on document_chunks"]
    RLS --> KW["Keyword top-k (pg_trgm)"]
    RLS --> VEC["Vector top-k (pgvector HNSW)<br/>only if pgvector + embedder"]
    KW --> M["Merge: reciprocal rank fusion, top 5<br/>(keyword only when no vectors)"]
    VEC --> M
    M --> G{"Relevance gate passed?"}
    G -->|No| NF["found=false: 'This is not in the documents you can access.'"]
    G -->|Yes| A{"ANSWER_PROVIDER=groq<br/>and no confidential source?"}
    A -->|Yes| GEN["Groq answer, citations validated<br/>(falls back to extractive on error)"]
    A -->|No| EXT["Extractive answer with [1]..[n]"]
    GEN --> OUT["Answer + numbered citations<br/>audit RAG_QUERY"]
    EXT --> OUT
    NF --> OUT
```

The MCP server calls this endpoint through the REST API with `X-Northstar-Client: mcp`; it has no database
access. Its one write tool, `start_renewal`, returns a preview unless `confirm=True` (ADR-0017).

## F17. Northstar Assistant turn (CC-11, CC-13, ADR-0018)

```mermaid
flowchart TD
    U["User message + recent turns<br/>(conversation held in the browser)"] --> T["POST /assistant/turn<br/>enforce_llm_quota"]
    T --> RT{"Router"}
    RT -->|"GROQ_API_KEY set"| GR["GroqRouter: rewrite follow-up into a standalone question,<br/>pick one read-only tool"]
    RT -->|"no key or Groq error"| RR["RulesRouter (deterministic)"]
    GR --> TOOL
    RR --> TOOL
    TOOL{"Tool"} --> T1["get_contract / get_supplier<br/>(visibility_predicate)"]
    TOOL --> T2["list_due_renewals / list_my_pending_reviews /<br/>list_expiring_compliance"]
    TOOL --> T3["search_documents → F16 retrieval<br/>(clause questions about a contract go here, CC-13)"]
    TOOL --> T4["refuse: write requests<br/>(AI never approves, signs or renews)"]
    T1 --> ANS["Answer card + suggestions<br/>audit ASSISTANT_TURN"]
    T2 --> ANS
    T3 --> ANS
    T4 --> ANS
```

## F18. Daily job: reminders and housekeeping (CC-14, ADR-0020)

```mermaid
flowchart TD
    S["Scheduler loop in the API process<br/>(SCHEDULER_ENABLED, at SCHEDULER_RUN_AT, BUSINESS_TIMEZONE)"] --> LK{"pg_try_advisory_xact_lock"}
    CLI["By hand or cron:<br/>python -m app.jobs.daily"] --> LK
    LK -->|"held by another worker"| SKIP["Skip; log it"]
    LK -->|acquired| ACT["Act as SCHEDULER_ACTOR_EMAIL (active user)"]
    ACT --> REM["run_reminders: 90/60/30 notice reminders, step due reminders,<br/>escalations, compliance expiry (idempotent, deduplicated)"]
    REM --> PURGE["Delete expired idempotency_keys"]
    PURGE --> LOG["Log start, end, counts; failures logged with the exception"]
```

`POST /notifications/run-reminders` stays available to Procurement and Admin for a re-run.

## F19. My reviews queue (CC-18)

```mermaid
flowchart LR
    S["Signed-in reviewer"] -->|Sidebar: My reviews| Q["/my-reviews"]
    D["Overview: Awaiting me"] --> Q
    Q --> API["GET contracts, bucket=AWAITING_ME"]
    API --> VIS["Server applies visibility predicate"]
    VIS --> LIST["Only active review steps assigned to this user"]
    LIST --> C["Open contract and review cycle"]
    C -->|Back| Q
```

The queue reuses the existing contract list and bucket. It adds no API endpoint and does not change reviewer permissions or sequential review rules.

