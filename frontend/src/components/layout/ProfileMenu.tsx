import { LogOut, User } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { UserSummary } from "../../api";
import { formatUserRole } from "../../utils/format";

interface ProfileMenuProps {
  user: UserSummary;
  onSignOut: () => void;
}

export function ProfileMenu({ user, onSignOut }: ProfileMenuProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [showTooltip, setShowTooltip] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!isOpen) return;

    function handlePointerDown(event: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsOpen(false);
        triggerRef.current?.focus();
      }
    }

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  return (
    <div ref={containerRef} className="relative flex items-center">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => {
          setIsOpen((prev) => !prev);
          setShowTooltip(false);
        }}
        onMouseEnter={() => {
          if (!isOpen) setShowTooltip(true);
        }}
        onMouseLeave={() => setShowTooltip(false)}
        onFocus={() => {
          if (!isOpen) setShowTooltip(true);
        }}
        onBlur={() => setShowTooltip(false)}
        aria-label="Profile"
        aria-expanded={isOpen}
        aria-haspopup="true"
        className="grid h-9 w-9 place-items-center rounded-full bg-[#33508a] text-white transition hover:bg-[#3f62a8] focus-visible:outline-2 focus-visible:outline-white"
      >
        <User className="h-4.5 w-4.5" aria-hidden="true" />
      </button>

      {showTooltip && !isOpen && (
        <div
          role="tooltip"
          className="pointer-events-none absolute right-0 top-full z-30 mt-2 whitespace-nowrap rounded-md bg-[#0f172a] px-2.5 py-1 text-xs font-medium text-white shadow-md"
        >
          {user.full_name}
        </div>
      )}

      {isOpen && (
        <div
          role="region"
          aria-label="Profile details"
          className="absolute right-0 top-full z-30 mt-2 w-56 rounded-xl border border-[var(--color-border)] bg-white py-2 text-[var(--color-foreground)] shadow-lg"
        >
          <div className="border-b border-[var(--color-border)] px-4 py-2.5">
            <div className="truncate text-sm font-semibold text-[var(--color-foreground)]">
              {user.full_name}
            </div>
            <div className="mt-1">
              <span className="inline-block rounded-full bg-[#eef2ff] px-2.5 py-0.5 text-xs font-medium text-[var(--color-primary)]">
                {formatUserRole(user.role)}
              </span>
            </div>
          </div>

          <div className="px-1.5 pt-1.5">
            <button
              type="button"
              onClick={() => {
                setIsOpen(false);
                onSignOut();
              }}
              className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm font-medium text-[var(--color-muted-foreground)] hover:bg-slate-100 hover:text-[var(--color-foreground)] focus-visible:outline-2 focus-visible:outline-[#1d4ed8]"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
