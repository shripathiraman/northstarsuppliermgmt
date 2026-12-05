# Northstar Assistant Panel (`design-system/northstar/pages/assistant.md`)

Overrides and extends `design-system/northstar/MASTER.md` for the floating Assistant panel and `/ask` full-screen view.

## Layout & Accessibility

- **Launcher:** Fixed bottom-right (`right-5 bottom-5`), Lucide `MessageSquare` + `"Assistant"`, `aria-haspopup="dialog"`, `aria-expanded`, toggled via click or `Ctrl + /`, hidden on login page.
- **Panel:** Non-modal `<aside>` (`aria-label="Northstar Assistant"`), `w-full md:w-[420px]`, `--color-card` surface with `--color-border`. Focus moves to composer on open; `Escape` closes and returns focus to launcher.
- **Header:** `"Northstar Assistant"`, router badge (`AI routing` / `Rules`), removable scope chip (`Scope: NS-YYYY-nnnn`), `"New chat"`, close button.
- **Conversation:** `aria-live="polite"` on newest assistant bubble; plain text only (no HTML from documents or model); client-built deep links; `motion-reduce:animate-none` on loading dot.
- **Footer:** `ShieldCheck` + `"Answers come from your documents and data you can access. The assistant never approves, signs or renews."`
