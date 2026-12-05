import type { WorkspaceView } from "../components/layout/Sidebar";

export const VIEW_PATHS: Record<WorkspaceView, string> = {
  overview: "/overview",
  workspace: "/workspace",
  ask: "/ask",
  "create-contract": "/contracts/new",
  suppliers: "/suppliers",
  documents: "/documents",
  "email-log": "/email-log",
  users: "/users",
};

const PATH_TO_VIEW: Record<string, WorkspaceView> = {
  "/overview": "overview",
  "/workspace": "workspace",
  "/ask": "ask",
  "/contracts/new": "create-contract",
  "/suppliers": "suppliers",
  "/documents": "documents",
  "/email-log": "email-log",
  "/users": "users",
};

export type AppRouteView = WorkspaceView | "contract-detail" | "supplier-detail";

export interface ResolvedRoute {
  view: AppRouteView;
  canonicalPath: string;
  contractId?: string;
  supplierId?: string;
}

/** Normalize pathname by stripping trailing slashes (preserving root "/"). */
export function normalizePathname(pathname: string): string {
  if (!pathname || pathname === "/") return "/";
  const trimmed = pathname.replace(/\/+$/, "");
  return trimmed || "/";
}

/** Resolve a URL pathname to an authorized route (including /contracts/:id and /suppliers/:id). */
export function resolveRouteFromPath(
  pathname: string,
  permissions: { canWrite: boolean; isAdmin: boolean },
): ResolvedRoute {
  const normalized = normalizePathname(pathname);
  const matched = PATH_TO_VIEW[normalized];
  if (matched) {
    if (matched === "create-contract" && !permissions.canWrite) {
      return { view: "workspace", canonicalPath: VIEW_PATHS.workspace };
    }
    if (matched === "users" && !permissions.isAdmin) {
      return { view: "workspace", canonicalPath: VIEW_PATHS.workspace };
    }
    return { view: matched, canonicalPath: VIEW_PATHS[matched] };
  }

  const contractMatch = normalized.match(/^\/contracts\/([^/]+)$/);
  if (contractMatch && contractMatch[1] !== "new") {
    const id = decodeURIComponent(contractMatch[1]);
    return {
      view: "contract-detail",
      contractId: id,
      canonicalPath: `/contracts/${encodeURIComponent(id)}`,
    };
  }

  const supplierMatch = normalized.match(/^\/suppliers\/([^/]+)$/);
  if (supplierMatch) {
    const id = decodeURIComponent(supplierMatch[1]);
    return {
      view: "supplier-detail",
      supplierId: id,
      canonicalPath: `/suppliers/${encodeURIComponent(id)}`,
    };
  }

  return { view: "workspace", canonicalPath: VIEW_PATHS.workspace };
}

/** Back-compat wrapper returning WorkspaceView for static routes. */
export function resolveViewFromPath(
  pathname: string,
  permissions: { canWrite: boolean; isAdmin: boolean },
): { view: WorkspaceView; canonicalPath: string } {
  const resolved = resolveRouteFromPath(pathname, permissions);
  if (resolved.view === "contract-detail" || resolved.view === "supplier-detail") {
    return { view: "workspace", canonicalPath: resolved.canonicalPath };
  }
  return { view: resolved.view, canonicalPath: resolved.canonicalPath };
}
