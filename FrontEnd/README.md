# Northstar Frontend

React + TypeScript frontend for the Northstar Contract Workspace. The first
screen follows page 5 of the supplied design PDF. It is currently a visual
prototype with illustrative data; API integration is not wired up yet.

```text
src/
  App.tsx
  main.tsx
  components/
    layout/       # Application shell and page layout
    shared/       # Reusable UI components
  features/
    auth/
      components/
      pages/      # LoginPage
      services/
      types/
    workspace/
      components/ # StatusTiles, ContractList, ContractDetail,
                  # ApprovalsPanel, ActivityFeed
      pages/      # WorkspacePage
      services/
      types/
    documents/
      components/ # DocumentViewer and version history
      services/
      types/
  lib/
    api/          # Shared fetch client and API configuration
    auth/         # Shared authentication state/helpers
  styles/
  types/          # Shared frontend types
```

## Development

Start the backend from the repository root in one terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

In another terminal, run the frontend from this folder:

```powershell
npm install
npm run dev
```

Open the URL printed by Vite (usually `http://127.0.0.1:5173/`) and sign in with
a seeded user's email and the password configured with `NORTHSTAR_SEED_PASSWORD`.
The development server proxies API requests to FastAPI on port `8000`. The
status tiles load their counts from the authenticated `/api/v1/workspace/summary`
endpoint.

Run `npm run build` for a TypeScript check and production build. Run
`npm run lint` for linting.
