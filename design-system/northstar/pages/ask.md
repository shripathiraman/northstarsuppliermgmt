# Ask Northstar Page (`design-system/northstar/pages/ask.md`)

Overrides and extends `design-system/northstar/MASTER.md` for `/ask` and the contract-scoped "Ask about this contract" panel.

> **Contract page (5 Dec 2026):** the inline compact Ask panel is no longer rendered on the contract page; the "Ask about this contract" card keeps its button, which opens Northstar Assistant scoped to the contract.

## Layout & Components

- **Container:** `max-w-4xl`, `p-4 sm:p-6`, card surface `--color-card` with `1px` `--color-border`.
- **Header:** Lucide `Sparkles` icon in `--color-accent-text`, `h1`/`h2` title, right-aligned mode badge (`Hybrid` / `Keyword`) and answer-kind badge (`Extractive` / `Generated`).
- **Question Form:** Single-line input (`minLength=3`, `maxLength=500`) with leading `Search` icon + primary CTA (`--color-accent` / `--color-on-accent`).
- **Suggested Questions:** 4 clickable chips (`--color-surface-subtle` + `--color-border`), wrapping cleanly on 375px–1440px. In a contract-scoped panel (CC-13, AC-22.18) they become 3 prompts naming the scoped contract ref (notice period, termination, awaiting my review).
- **Contract card (CC-13, AC-22.16):** `<ref> · <title>` with a formatted status badge, then Supplier, Notice deadline (`formatDate`), Days to notice in a 1-column grid (2 columns from `sm`), and **Open contract**. No Owner/Expiry fields: `get_contract` does not return them.
- **Answer Region:** `aria-live="polite"`. Plain text only (no HTML rendering from document text). Loading skeleton uses `animate-pulse`.
- **Citation Chips:** `<button type="button">` with `FileText` icon, `[n]` index, owner label, document/agreement title + version + status, section, and page (`p.n`). Clicking opens `DocumentViewer` at that version and `#page=n`.
- **Not-found State:** Displays `"This is not in the documents you can access."` and `"Only documents you can access are searched."` identically for absent and unauthorized documents.
- **Footer:** `ShieldCheck` icon + `"Answers quote your documents. Northstar's assistant never approves, signs or renews."`
