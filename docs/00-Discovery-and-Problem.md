# 00 – Discovery and problem

Business context for Northstar Supplier Contract Management. The PRD ([01-PRD.md](01-PRD.md)) builds on this
document. Decisions taken from it are recorded in [adr/](adr/).

> All people, events and figures are **fictional** sample inputs for the Testleaf FDE challenge, not verified
> business records (discovery answers, header).

## 1. Problem statement

Northstar's supplier contracts are spread across Excel (dates and trackers), SharePoint (drafts and signed files),
Outlook (reviews and approvals), Teams (chasing updates) and the ERP (supplier and PO reference) (Q54, Q29).
No one place answers four basic questions about a contract:

1. Who owns it?
2. What is the next action, and who has it?
3. When is the notice deadline?
4. Which document version is the approved one?

The result is **missed notice deadlines** (a renewal is noticed too late and a temporary extension has to be
arranged – Q01, Q19), **approvals that stall** because nobody can see whose turn it is (Q28, Q11), and
**wrong-version risk** (Legal reviews an older draft while Finance prices a newer one – Q19, Q37).

The underlying pain is not "search is hard". It is: *notice deadlines are missed because nobody can see, in one
place, who owns the next action on each contract and which version is approved* (Q03, Q32).

The business owner ranks the goals: **control and compliance** first, **speed and less chasing** second,
**staff experience** third (Q04). The project fails if people return to email and Excel, if dates or the signed
version are wrong, if someone reads a confidential agreement without permission, or if nobody can tell who must act
next (Q07).

## 2. Discovery method and sources

| Source | Path | Used for |
|---|---|---|
| Learner brief (26 Nov 2026) | [reference/Testleaf_FDE_Supplier_CLM_Learner_Discovery_Brief.pdf](reference/Testleaf_FDE_Supplier_CLM_Learner_Discovery_Brief.pdf) | Customer, required outcome, what to submit (§5), assessment |
| Week 8 build-challenge brief | [reference/Testleaf_FDE_Week8_Northstar_Contract_Management.pdf](reference/Testleaf_FDE_Week8_Northstar_Contract_Management.pdf) | Target workflow, workspace concept, RAG/MCP rules, four pass/fail checks (slide 10) |
| Business-owner questionnaire answers (28 Nov 2026) | [discovery/discovery-answers-81.txt](discovery/discovery-answers-81.txt) | 81 answers (Q01–Q81) plus three supporting tables |

Method: a written questionnaire of 81 questions in 14 groups (A–N) answered by the business owner (Babu, role-play),
followed by three supporting-data prompts (where information lives, users, approval authorities). The answers
are short business-owner notes, marked "review and confirm before implementation". Where this documentation
quotes a business rule, it cites the answer as `Qnn`.

## 3. The 81 answers in one line each

The source file is authoritative; these lines are summaries for navigation.

### A. Business objective and outcomes

| Q | Summary |
|---|---|
| Q01 | Trigger: IT support contract due 31 Oct 2026 was spotted only on 24 Oct; a one-month emergency extension was needed. |
| Q02 | Success in 6 months: no missed renewal/notice date, clear owner and next action, standard contracts in 5 working days, signed copy found in < 2 min. |
| Q03 | Biggest concern is missed renewals and notice dates; slow approvals and wrong versions come next. |
| Q04 | Priority: control and compliance, then speed, then staff experience; cost not at the expense of control. |
| Q05 | Earlier fixes (Excel tracker, SharePoint folders) went stale because nobody owned updates. |
| Q06 | Related goals: cross-division supplier view, overlapping services, cleaner pricing for budgets, audit traceability. |
| Q07 | Failure: back to email/Excel, wrong dates or signed version, unauthorized confidential access, unclear next actor. |

### B. Stakeholders, roles and decision rights

| Q | Summary |
|---|---|
| Q08 | Business unit owns the need, Procurement the record, Legal/Finance/Compliance review, a named business owner tracks after signing. |
| Q09 | Responsibilities per group: Procurement commercial, Legal clauses, Finance budget/value, Compliance risk, business owner need and renewal. |
| Q10 | Doer and decider differ: analyst does paperwork, manager decides, only an authorized signatory signs. |
| Q11 | Procurement feels the pain; Legal, Finance and travelling approvers cause waiting. |
| Q12 | About 8 Procurement, 4 Legal, 5 Finance, 3 Compliance, 25 business owners across five divisions (estimate). |
| Q13 | Core steps shared; IT needs security/data review, Facilities insurance, Consulting milestone review. |
| Q14 | Business managers or nominated requesters raise needs; Procurement checks it is genuine and **not a duplicate**. |
| Q15 | Higher-value contracts go to division heads/Finance leadership; **exact thresholds still to confirm**. |
| Q16 | Leave cover is ad hoc today; need an approved delegate with a record of reassignment. |
| Q17 | Suppliers deal mainly with Procurement by email/Teams; Legal joins hard negotiations. |

### C. Current process – real contracts

| Q | Summary |
|---|---|
| Q18 | Recent renewal: email → quote → amendment → Legal (Word) → Finance → manager → signatory; longest wait ~1 week. |
| Q19 | Bad case: October renewal noticed a week before expiry; Legal and Finance worked on different versions; extension agreed. |
| Q20 | Stages: request, supplier check, draft, review, approval, signing, filing, tracking, renewal/closure; not all apply to every contract. |
| Q21 | Requests arrive by email (sometimes Teams) with quote and scope; Procurement adds them to Excel later. |
| Q22 | Drafts come from the Northstar template, the supplier's template, or last year's signed copy (risk of copying old clauses). |
| Q23 | Redlines travel as Word files by email; "final_v2" names cause confusion; no single history. |
| Q24 | Mostly e-signed PDFs, a few wet-ink scans; only the designated signatory executes. |
| Q25 | Signed PDF goes to SharePoint and the Excel tracker, sometimes days late. |
| Q26 | Renewals, extensions and material changes reuse the same controls but not always the full process; material change means Legal and Finance review again. |
| Q27 | Exit: owner recommends, Procurement checks notice, Legal reviews, approver confirms; proof of timely notice must be kept. |
| Q28 | Handoffs are manual emails; reviewers do not always know the current version; no task queue. |
| Q29 | Reminders, version checks, renewals and chasing are manual; SharePoint and ERP partly support. |
| Q30 | Divisions describe the process differently; the procurement procedure and delegation policy are the reference. |
| Q31 | An SOP and approval matrix exist in SharePoint but no end-to-end process map. |

### D. Pain points and evidence

| Q | Summary |
|---|---|
| Q32 | Fix missed renewal and notice deadlines first; a dashboard alone will not solve it. |
| Q33 | Legal review of changed terms is the main bottleneck; evidence is complaints, no cycle-time report. |
| Q34 | "Duplication" = same supplier data re-entered, near-identical attachments, two divisions contracting the same supplier, repeated checks. |
| Q35 | "Missed commitments" = notice periods and renewal decisions, plus SLA follow-up and own approvals. |
| Q36 | "Inconsistent access" = both too little and too much access; permissions depend on folder owners. |
| Q37 | Examples: October renewal, late September service report, August pricing-amendment search, Legal reviewing an old version. |
| Q38 | Each team blames a different cause: manual reminders, incomplete documents, changing prices, no status visibility. |
| Q39 | See §4 – what is evidenced and what still needs checking. |
| Q40 | Suppliers are sometimes late or incomplete; internal visibility of whose turn it is is still needed. |
| Q41 | Real risks: wrong signed terms, missed notice dates, broad document access; late status updates are lower risk. |

### E. Volumes and baselines

| Q | Summary |
|---|---|
| Q42 | ~1,200 active agreements, ~650 suppliers, ~25 new and ~15 renewals a month (tracker estimates). |
| Q43 | Request-to-signature 12–20 working days typical, 3–5 fastest, 45–60 complex (estimates). |
| Q44 | Three renewals caught late or nearly missed in 12 months; cost not verified. |
| Q45 | Targets: zero missed notice deadlines, one current version and owner per contract, 5 working days, < 2 min to find, all decisions visible. |

### F. Approvals and rules

| Q | Summary |
|---|---|
| Q46 | Order: business owner → Procurement → Finance → Legal (non-standard) → Compliance (higher risk) → delegated authority signs. |
| Q47 | Value, IT/data category, non-standard clauses, risk and division change who approves. |
| Q48 | A rejection goes back to whoever must fix it, keeps the reason and version, and does not restart still-valid reviews. |
| Q49 | Never: self-approval, signing before reviews, hidden change to an approved document, unauthorized sensitive access, AI approving or signing. |

### G. Documents and dates

| Q | Summary |
|---|---|
| Q50 | The signed PDF should be official; want a clear current-approved label and full version history. |
| Q51 | Key dates: end date and notice deadline, effective and renewal dates, price review, certificate expiry. |
| Q52 | Some contracts auto-renew; notice is 30/60/90 days; the signed notice clause should drive reminders. |
| Q53 | Required fields: supplier ID/name, division, category, owner, type, value, currency, dates, notice, renewal terms, status, next action, approvals, signed version, SharePoint reference. |

### H. Systems and data

| Q | Summary |
|---|---|
| Q54 | Tools today: SharePoint, Outlook/Teams, Excel, ERP, some e-signing. |
| Q55 | Source of truth: signed agreement for clauses and dates, **ERP for supplier IDs and details**, delegation policy for authority. |
| Q56 | Long term read suppliers from ERP and keep SharePoint during transition; **simulated integration is acceptable** for the build. |
| Q57 | Corporate accounts today; for the pilot, test users with clear roles and secure login. |

### I. Access and audit

| Q | Summary |
|---|---|
| Q58 | Business owners see their division's contracts, Procurement assigned records, reviewers what is routed to them; confidential needs separate permission. |
| Q59 | HR, legal-advisory and sensitive-pricing agreements are confidential; only owners and authorized reviewers; search and AI follow the same rule. |
| Q60 | Requester creates, Procurement edits and uploads versions, reviewers review, delegated approver approves, signatory signs; nobody deletes audit history. |
| Q61 | Audit shows who, role, when, version, contract, decision, comments, delegation, changes and failed permission attempts; never silently edited. |

### J. Failures

| Q | Summary |
|---|---|
| Q62 | Concurrent edits: one current editable version, warn on change, never silently overwrite, audit both. |
| Q63 | Show clear success/pending; reopening shows the real decision; refresh must not create a second approval. |
| Q64 | Never twice: the same approval, a renewal or supplier notice, a contract created on retry, payment or signing. |
| Q65 | Before approved/active: document, supplier and owner present, reviews done, approved version = signed version, signed copy and effective date. |

### K. Document search

| Q | Summary |
|---|---|
| Q66 | Common questions: expiry/notice, price and payment terms, liability/data clauses, who approved which version. |
| Q67 | Trusted sources: signed agreement and amendments, procurement policy, clause templates, supplier compliance documents. |
| Q68 | Answers only from documents the user may see; no leaking text, summaries or file names. |
| Q69 | Every answer cites file, clause/page and version; say so when the answer is not in trusted material. |

### L. Assistants and tools

| Q | Summary |
|---|---|
| Q70 | People decide supplier choice, spend, risk acceptance, renew/terminate, changes and signing; AI only suggests. |
| Q71 | Typical questions: what expires in 60 days, what awaits me, find the notice clause, summarize version changes. |
| Q72 | Start read-and-report; drafts allowed; a person confirms before anything is sent or changed. |
| Q73 | Assistant has exactly the user's access; audit tool calls; permission checks in the backend. |

### M. Usability

| Q | Summary |
|---|---|
| Q74 | Procurement daily, owners weekly, Legal/Finance on assignment, senior managers via dashboards and approvals. |
| Q75 | In under a minute: find a contract by supplier or ID, see signed version and expiry, see pending approval, approve with a comment. |
| Q76 | Task list at sign-in, email alerts, renewal reminders at 90/60/30 days, escalation on ignored critical dates. |
| Q77 | Approvers switch from email if they get one-click document access, clear context and fast approve/send-back. |

### N. MVP scope

| Q | Summary |
|---|---|
| Q78 | Pilot: renewal decision and approval for an existing IT support contract in one division, with alert, review, human approval and status update. |
| Q79 | Out of v1: supplier portal, live ERP, real payments, production e-signing, bulk migration, production deployment. |
| Q80 | Demo must show: sample supplier and expiring contract, owner/expiry/notice, cited clause, renewal routed and approved, denied access, audit, failed/retry. |
| Q81 | Simulate ERP, email and e-signature; test users for SSO; records, dates, approvals, permissions, RAG, one MCP tool and tests must be real. |

**Supporting tables.** Where information lives (Excel tracker, SharePoint, Outlook, ERP); user counts per role (as
Q12); approval authorities (business manager, Finance, Legal, Compliance/IT Security, authorized signatory; delegation
only to named replacements, limits to confirm).

## 4. Evidence vs reported concerns (Q39)

| Problem | Status | Evidence |
|---|---|---|
| October IT renewal delay | **Evidenced** | Emails and extension paperwork (Q39, Q01) |
| Document version mismatch (Legal on older draft) | **Verifiable** | Attachments can be compared (Q39, Q37) |
| Folder access problem | **Evidenced** | IT service ticket (Q39, Q36) |
| Frequency and financial impact of missed renewals | **Reported, not verified** | Finance must confirm any cost; "don't assume a penalty" (Q39, Q44) |
| Legal review as main bottleneck | **Reported** | Based on email follow-ups and complaints; no cycle-time report (Q33) |
| Volumes and cycle times | **Estimates** | Tracker estimates, not an audited inventory (Q42, Q43) |

## 5. Baselines and targets (Q42–Q45)

| Measure | Baseline (estimate) | Target | Source |
|---|---|---|---|
| Missed or nearly missed renewals | 3 in 12 months | Zero missed notice deadlines | Q44, Q45 |
| Standard agreement, request → signature | 12–20 working days | ≤ 5 working days (clean, complete documents) | Q43, Q45, Q02 |
| Time to find the signed copy | Not measured | < 2 minutes | Q02, Q45 |
| Current version and owner per active contract | No single record | One current version and one named owner | Q45 |
| Approval decisions visible with date and reason | Spread over email | 100 % | Q45, Q61 |
| Volume | ~1,200 agreements, ~650 suppliers, ~40 new/renewal per month | – | Q42 |

MVP1 measures what the build can measure: time to find owner, next action, notice deadline and approved document,
and tile counts matching the business rules ([01-PRD.md](01-PRD.md) §Success Metrics).

## 6. Open decisions

Each item needs a decision before it is built. Until then the current behaviour stays as described.

| # | Decision needed | Current behaviour | Source | Owner |
|---|---|---|---|---|
| OD-1 | **Delegation thresholds** – monetary limits that route a contract to division head, Finance leadership or senior Legal/Compliance, and named delegates for leave | Approvers are assigned by hand; no value threshold or delegation | Q15, Q16, supporting table 3 | Business owner with Finance (delegation policy) |
| OD-2 | **Division visibility** – should business owners see all contracts of their division (Q58) rather than only contracts they own, approve or act on? | SCOPED = owner, approver, next-action owner, creator; no division concept in the data model ([ADR-0001](adr/0001-visibility-scoped-and-confidential.md)) | Q58 | Business owner |
| OD-3 | **RETURNED reason mandatory** – must a return decision carry a reason? | `note` is optional on `POST /approvers/decision` | Q48, Q61 | Procurement product owner |
| OD-4 | **Supplier code / ERP ID in contract search** – should search also match `SUP-nnnn` and the ERP reference? | **Decided (CC-07):** Search matches `contract_ref`, `title`, `Supplier.name`, `Supplier.supplier_code`, and `Supplier.erp_reference`. AC-4.9 updated accordingly. | Q75 | Procurement product owner |
| OD-5 | **Real ERP integration** – when and how to read the live supplier master | Simulated adapter over a JSON file ([ADR-0006](adr/0006-erp-optional-simulated-master.md)) | Q55, Q56, Q79, Q81 | Business owner with IT (ERP owner) |
| ~~OD-6~~ | ~~**Notification channel**~~ – **closed 29 Nov 2026**: in-app notifications + simulated email log; 90/60/30 reminders once per threshold; Monday escalation to Procurement & Admin ([ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md), CC-03) | Built (US-12) | Q76, Q81 | Business owner |
| OD-7 | **At risk measured from the notice deadline or the expiry date** | Notice deadline (BR-3) | [01-PRD.md](01-PRD.md) Open Questions | Business owner |
| OD-8 | **Business "today" in Europe/Luxembourg** – confirm the time zone | `Europe/Luxembourg` (BR-2) | [01-PRD.md](01-PRD.md) Open Questions | Procurement product owner |
| ~~OD-9~~ | ~~**Visibility fallback when `VISIBILITY_MODE` is not set**~~ – **closed 29 Nov 2026**: `AuthSettings.visibility_mode` in `backend/app/auth/config.py` defaults to `SCOPED` when `VISIBILITY_MODE` is unset ([ADR-0001](adr/0001-visibility-scoped-and-confidential.md)) | `SCOPED` default in code and `.env.example` | `backend/app/auth/config.py`, [ADR-0001](adr/0001-visibility-scoped-and-confidential.md) | Engineering, confirmed by the product owner |

Closed decisions are recorded as ADRs in [adr/](adr/).
