import {
  Building2,
  FilePlus2,
  FolderOpen,
  Gauge,
  LayoutDashboard,
  ListChecks,
  Mail,
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
  Users,
} from "lucide-react";

export type WorkspaceView =
  | "overview"
  | "workspace"
  | "my-reviews"
  | "ask"
  | "create-contract"
  | "suppliers"
  | "documents"
  | "email-log"
  | "users";

interface SidebarProps {
  activeView: WorkspaceView;
  canWrite: boolean;
  isAdmin: boolean;
  collapsed: boolean;
  onToggleCollapse: () => void;
  onSelectView: (view: WorkspaceView) => void;
}

interface NavItem {
  id: WorkspaceView;
  label: string;
  icon: typeof LayoutDashboard;
  requiresWrite?: boolean;
  requiresAdmin?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", icon: Gauge },
  { id: "my-reviews", label: "My reviews", icon: ListChecks },
  { id: "workspace", label: "Workspace", icon: LayoutDashboard },
  { id: "ask", label: "Ask Northstar", icon: Sparkles },
  {
    id: "create-contract",
    label: "Contract Creation",
    icon: FilePlus2,
    requiresWrite: true,
  },
  { id: "suppliers", label: "Suppliers", icon: Building2 },
  { id: "documents", label: "Documents", icon: FolderOpen },
  { id: "email-log", label: "Email log", icon: Mail },
  {
    id: "users",
    label: "Users",
    icon: Users,
    requiresAdmin: true,
  },
];

export function Sidebar({
  activeView,
  canWrite,
  isAdmin,
  collapsed,
  onToggleCollapse,
  onSelectView,
}: SidebarProps) {
  const visibleItems = NAV_ITEMS.filter(
    (item) =>
      (!item.requiresWrite || canWrite) && (!item.requiresAdmin || isAdmin),
  );

  return (
    <aside
      aria-label="Primary navigation"
      className={`flex shrink-0 flex-col border-r border-(--color-border) bg-(--color-card) transition-all duration-150 ${
        collapsed ? "w-16" : "w-56"
      }`}
    >
      <div
        className={`flex items-center border-b border-(--color-border) px-3 py-2.5 ${
          collapsed ? "justify-center" : "justify-between"
        }`}
      >
        {!collapsed && (
          <span className="text-[11px] font-bold tracking-widest text-(--color-muted-foreground) uppercase">
            Navigation
          </span>
        )}
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-sm text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring)"
        >
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>

      <nav aria-label="Workspace sections" className="flex-1 space-y-1 p-2">
        {visibleItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeView === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectView(item.id)}
              aria-current={isActive ? "page" : undefined}
              title={collapsed ? item.label : undefined}
              className={`flex w-full cursor-pointer items-center gap-3 rounded-sm px-3 py-2.5 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--color-ring) ${
                collapsed ? "justify-center px-0" : ""
              } ${
                isActive
                  ? "border-l-2 border-(--color-accent) bg-(--color-accent-subtle) font-semibold text-(--color-accent-text)"
                  : "text-(--color-muted-foreground) hover:bg-(--color-surface-subtle) hover:text-(--color-foreground)"
              }`}
            >
              <Icon className="h-4.5 w-4.5 shrink-0" aria-hidden="true" />
              {!collapsed && <span className="truncate">{item.label}</span>}
            </button>
          );
        })}
      </nav>

      {!collapsed && (
        <div className="border-t border-(--color-border) px-3 py-3 text-[11px] text-(--color-muted-foreground)">
          NorthStar · Contract &amp; Supplier Workspace
        </div>
      )}
    </aside>
  );
}
