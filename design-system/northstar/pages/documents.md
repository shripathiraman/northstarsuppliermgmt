# Page: Documents (`/documents`)

- **Role access:** All signed-in users. Write actions on Library documents are hidden for non-Procurement/Admin roles.
- **Layout:** Follows `MASTER.md` (single-row header, collapsible sidebar with `Documents` nav item, `var(--color-card)` surfaces, Lucide icons).
- **Tabs:**
  - **All documents:** Filter bar (search box with `Titles` | `Inside documents` mode toggle, owner type, document type, expiring within 30/60 days, `Include archived` checkbox for Procurement/Admin) + paginated table (`Type`, `Title`, `Owner`, `Expiry`, `Current version`, `Text`, `Actions`).
  - **Library:** Grouped sections by `DocumentType` (`POLICY`, `DELEGATION_MATRIX`, `CONTRACT_TEMPLATE`, `CLAUSE_TEMPLATE`) with `Add library document` CTA for Procurement/Admin.
- **Table behavior:** The All documents table fills the remaining workspace height and scrolls independently, keeping pagination visible below it. Library, supplier, and contract document tables use a bounded scroll area with pagination below.
- **Inside documents search mode:** Queries `/documents/search` (min 3 chars), renders hit title, owner label, version, page/section, snippet (≤240 chars), and `Open in viewer` button.
- **Drawer & Modals:** `DocumentDetailDrawer` (metadata, version history, extraction status, audit trail), `UploadDocumentModal` (drag-and-drop + keyboard-accessible file button + duplicate warning flow), `ArchiveDocumentModal`, and `DocumentViewer`.
