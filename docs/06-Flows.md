# Flows – Northstar Contract Workspace MVP1

Rendered PNGs of each diagram are in `docs/img/`.

## F1. MVP1 at a glance – how data gets in and how users see it

```mermaid
flowchart LR
    subgraph REG["Data, workflow & user administration (UI views + Swagger / Postman)"]
        P1["Procurement / Admin"] --> S1["Suppliers UI & API<br/>POST/PATCH /suppliers"]
        P1 --> S2["Contract Creation Wizard & API<br/>POST/PATCH /contracts"]
        S2 --> S3["Upload draft / signed version<br/>POST /contracts/{id}/versions"]
        S2 --> S4["Assign approvers<br/>PUT /contracts/{id}/approvers"]
        AP1["Assigned approvers"] --> S5["Submit decision (DONE / RETURNED)<br/>POST /contracts/{id}/approvers/decision"]
        AD["Admin only"] --> U1["Users UI & API<br/>POST/PATCH /admin/users"]
    end
    subgraph CORE["FastAPI – one authorization layer"]
        AUTH{"Signed in?<br/>Role + visibility (BR-7)"}
    end
    DB[("PostgreSQL (northstar)<br/>users · suppliers · contracts · versions<br/>version_files · approvals · audit")]
    S1 --> AUTH
    S2 --> AUTH
    S3 --> AUTH
    S4 --> AUTH
    S5 --> AUTH
    U1 --> AUTH
    AUTH --> DB
    subgraph UI["Contract Workspace (React) – read only"]
        W1["Status tiles<br/>Due soon · Awaiting me · At risk"]
        W2["Contract list + search"]
        W3["Contract detail"]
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
    P->>API: POST /suppliers {name, country, category}
    API->>DB: check duplicate (name+country, ERP ref)
    API->>DB: insert supplier + audit
    API-->>P: 201 SUP-0001
    P->>API: POST /contracts {supplier, owner, dates, notice period}
    API->>API: validate dates, supplier ACTIVE, owner exists
    API->>DB: insert contract (notice_deadline calculated) + audit
    API-->>P: 201 NS-2026-0001, notice_deadline
    P->>API: POST /contracts/{id}/versions (file, DRAFT)
    API->>API: check type (PDF/DOCX), size ≤ 20 MB, sha256
    API->>DB: next version_no, reset stale reviews if any, store BYTEA + audit
    API-->>P: 201 v1 DRAFT
    P->>API: PUT /contracts/{id}/approvers [...]
    API->>API: no self-approval, no duplicates, preserve prior decisions
    API->>DB: diff-update approvals + full diff audit
    API-->>P: 200
    Note over P,DB: Assigned reviewers submit POST /approvers/decision (DONE/RETURNED);<br/>all DONE promotes DRAFT → APPROVED and contract → APPROVED
```

## F5. Every request goes through the same authorization barrier

```mermaid
flowchart TD
    A([Request]) --> B{Bearer token valid<br/>and not expired?}
    B -->|No| B1[401 UNAUTHORIZED]
    B -->|Yes| C{Request type?}
    C -->|Admin route /admin/users| DA{Role = ADMIN?}
    DA -->|No| D1[403 FORBIDDEN<br/>audited PERMISSION_DENIED]
    DA -->|Yes| E[Validate business & email rules] --> E1{Valid?}
    C -->|Approval decision /approvers/decision| AP{Visible & assigned approver?}
    AP -->|No| D1
    AP -->|Yes| E
    C -->|Write POST / PATCH / PUT| D{Role = PROCUREMENT or ADMIN?}
    D -->|No| D1
    D -->|Yes| E
    E1 -->|No| E2[422 / 409 with error code]
    E1 -->|Yes| E3[Write + audit event] --> OK[2xx]
    C -->|No – read| M{VISIBILITY_MODE}
    M -->|ALL – MVP1| I
    M -->|SCOPED – later| F{Contract-specific?}
    F -->|No – list / summary| G[Apply visibility filter BR-7<br/>to the query] --> OK
    F -->|Yes| H{"User is owner, approver,<br/>next-action owner,<br/>or Procurement / Admin?"}
    H -->|No| H1[404 CONTRACT_NOT_FOUND<br/>existence not revealed · audited]
    H -->|Yes| I[Return data<br/>file views are audited] --> OK
```

## F6. Where MVP1 sits in the full Northstar journey

```mermaid
flowchart LR
    R[Request] --> RV[Review] --> AP[Approve] --> SG[Sign] --> MG[Manage<br/>dates + obligations] --> RN[Renew / Exit]
    MVP1["MVP1 – Contract Workspace<br/>see status, owner, dates,<br/>approved version"]:::mvp -.-> MG
    MVP1 -.-> RV
    MVP2["MVP2 – Review & Renewal<br/>workflow"]:::next -.-> AP
    MVP2 -.-> RN
    MVP3["MVP3 – RAG + MCP<br/>clause search, Q&A with citation"]:::next -.-> MG
    classDef mvp fill:#0b6e4f,color:#fff,stroke:#0b6e4f
    classDef next fill:#e8eef7,color:#333,stroke:#9aa9c2,stroke-dasharray: 4 3
```
