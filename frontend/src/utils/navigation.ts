import type { WorkspaceView } from "../components/layout/Sidebar";

export const VIEW_PATHS: Record<WorkspaceView, string> = {
  workspace: "/workspace",
  "create-contract": "/contracts/new",
  suppliers: "/suppliers",
  "email-log": "/email-log",
  users: "/users",
};

const PATH_TO_VIEW: Record<string, WorkspaceView> = {
  "/workspace": "workspace",
  "/contracts/new": "create-contract",
  "/suppliers": "suppliers",
  "/email-log": "email-log",
  "/users": "users",
};

/** Normalize pathname by stripping trailing slashes (preserving root "/"). */
export function normalizePathname(pathname: string): string {
  if (!pathname || pathname === "/") return "/";
  const trimmed = pathname.replace(/\/+$/, "");
  return trimmed || "/";
}

/** Resolve a URL pathname to an authorized WorkspaceView and canonical path. */
export function resolveViewFromPath(
  pathname: string,
  permissions: { canWrite: boolean; isAdmin: boolean },
): { view: WorkspaceView; canonicalPath: string } {
  const normalized = normalizePathname(pathname);
  const matched = PATH_TO_VIEW[normalized];
  if (!matched) {
    return { view: "workspace", canonicalPath: VIEW_PATHS.workspace };
  }
  if (matched === "create-contract" && !permissions.canWrite) {
    return { view: "workspace", canonicalPath: VIEW_PATHS.workspace };
  }
  if (matched === "users" && !permissions.isAdmin) {
    return { view: "workspace", canonicalPath: VIEW_PATHS.workspace };
  }
  return { view: matched, canonicalPath: VIEW_PATHS[matched] };
}
