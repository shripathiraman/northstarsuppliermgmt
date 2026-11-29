import { Check, ChevronDown } from "lucide-react";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
} from "react";

export interface SearchableSelectOption {
  value: string;
  label: string;
  code?: string;
  displayLabel?: string;
  searchText?: string;
}

export type SearchableSelectInvalidReason = "empty" | "invalid";

interface SearchableSelectProps {
  id: string;
  value: string;
  options: readonly SearchableSelectOption[];
  onChange: (value: string) => void;
  placeholder?: string;
  listboxLabel: string;
  emptyMessage?: string;
  error?: string | null;
  errorId?: string;
  required?: boolean;
  allowEmpty?: boolean;
  compact?: boolean;
  clearError?: () => void;
  onInvalid?: (reason: SearchableSelectInvalidReason, rawInput: string) => void;
  resolveInput?: (
    rawInput: string,
    options: readonly SearchableSelectOption[],
  ) => string | null;
  filterOptions?: (
    query: string,
    options: readonly SearchableSelectOption[],
  ) => SearchableSelectOption[];
}

function defaultResolveInput(
  rawInput: string,
  options: readonly SearchableSelectOption[],
): string | null {
  const trimmed = rawInput.trim();
  if (!trimmed) {
    const emptyOpt = options.find((o) => o.value === "");
    return emptyOpt ? "" : null;
  }
  const lower = trimmed.toLowerCase();
  const exact = options.find(
    (o) =>
      o.label.toLowerCase() === lower ||
      o.displayLabel?.toLowerCase() === lower ||
      o.code?.toLowerCase() === lower,
  );
  return exact ? exact.value : null;
}

function defaultFilterOptions(
  query: string,
  options: readonly SearchableSelectOption[],
): SearchableSelectOption[] {
  const q = query.trim().toLowerCase();
  if (!q) return [...options];

  const scored: { option: SearchableSelectOption; rank: number }[] = [];
  for (const option of options) {
    const codeLower = option.code?.toLowerCase() ?? "";
    const labelLower = option.label.toLowerCase();
    const displayLower = option.displayLabel?.toLowerCase() ?? "";
    const extraLower = option.searchText?.toLowerCase() ?? "";

    if (codeLower && codeLower === q) {
      scored.push({ option, rank: 0 });
    } else if (codeLower && codeLower.startsWith(q)) {
      scored.push({ option, rank: 1 });
    } else if (
      labelLower.startsWith(q) ||
      (displayLower && displayLower.startsWith(q))
    ) {
      scored.push({ option, rank: 2 });
    } else if (
      labelLower.includes(q) ||
      (displayLower && displayLower.includes(q)) ||
      (codeLower && codeLower.includes(q)) ||
      (extraLower && extraLower.includes(q))
    ) {
      scored.push({ option, rank: 3 });
    }
  }

  scored.sort((a, b) => a.rank - b.rank);
  return scored.map((entry) => entry.option);
}

export function SearchableSelect({
  id,
  value,
  options,
  onChange,
  placeholder = "Type to search...",
  listboxLabel,
  emptyMessage = "No matching options found.",
  error = null,
  errorId,
  required = false,
  allowEmpty = false,
  compact = false,
  clearError,
  onInvalid,
  resolveInput = defaultResolveInput,
  filterOptions = defaultFilterOptions,
}: SearchableSelectProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [isFiltering, setIsFiltering] = useState(false);
  const [isEditingText, setIsEditingText] = useState(false);
  const [searchText, setSearchText] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const selectAllOnMouseUpRef = useRef(false);

  const selectedOption = useMemo(
    () => options.find((opt) => opt.value === value),
    [options, value],
  );

  const displayValue = isEditingText
    ? searchText
    : (selectedOption?.label ?? "");

  const filteredOptions = useMemo(
    () => (isFiltering ? filterOptions(searchText, options) : [...options]),
    [isFiltering, filterOptions, searchText, options],
  );

  useEffect(() => {
    if (!isOpen) return;
    function handleOutsideClick(event: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
        setIsFiltering(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [isOpen]);

  function selectOption(opt: SearchableSelectOption) {
    onChange(opt.value);
    setIsEditingText(false);
    setSearchText("");
    setIsOpen(false);
    setIsFiltering(false);
    clearError?.();
  }

  function handleBlur(e: FocusEvent<HTMLDivElement>) {
    const nextFocused = e.relatedTarget as Node | null;
    if (nextFocused && containerRef.current?.contains(nextFocused)) {
      return;
    }
    setIsOpen(false);
    setIsFiltering(false);

    if (!isEditingText) {
      if (!value && !allowEmpty) {
        onInvalid?.("empty", "");
      }
      return;
    }

    const resolved = resolveInput(searchText, options);
    if (resolved !== null) {
      onChange(resolved);
      setIsEditingText(false);
      setSearchText("");
      clearError?.();
    } else if (!onInvalid && !allowEmpty) {
      setIsEditingText(false);
      setSearchText("");
    } else if (searchText.trim().length === 0) {
      onChange("");
      setIsEditingText(false);
      setSearchText("");
      if (allowEmpty) {
        clearError?.();
      } else {
        onInvalid?.("empty", "");
      }
    } else {
      onChange("");
      onInvalid?.("invalid", searchText);
    }
  }

  function handleKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setActiveIndex(0);
      } else if (filteredOptions.length > 0) {
        setActiveIndex((prev) => (prev + 1) % filteredOptions.length);
      }
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setActiveIndex(Math.max(filteredOptions.length - 1, 0));
      } else if (filteredOptions.length > 0) {
        setActiveIndex(
          (prev) =>
            (prev - 1 + filteredOptions.length) % filteredOptions.length,
        );
      }
      return;
    }
    if (e.key === "Enter" && isOpen) {
      if (filteredOptions.length > 0) {
        e.preventDefault();
        const chosen = filteredOptions[activeIndex] ?? filteredOptions[0];
        selectOption(chosen);
      } else if (isEditingText) {
        e.preventDefault();
        onChange("");
        onInvalid?.(
          searchText.trim().length === 0 ? "empty" : "invalid",
          searchText,
        );
      }
      return;
    }
    if (e.key === "Escape" && isOpen) {
      e.preventDefault();
      e.stopPropagation();
      setIsOpen(false);
      setIsFiltering(false);
    }
  }

  const listboxId = `${id}-listbox`;
  const activeOption = isOpen ? filteredOptions[activeIndex] : undefined;

  return (
    <div ref={containerRef} onBlur={handleBlur} className="relative">
      <div className="relative mt-1">
        <input
          ref={inputRef}
          id={id}
          type="text"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={isOpen}
          aria-controls={listboxId}
          aria-activedescendant={
            activeOption ? `${id}-option-${activeOption.value || "empty"}` : undefined
          }
          aria-invalid={Boolean(error)}
          aria-describedby={error && errorId ? errorId : undefined}
          required={required}
          value={displayValue}
          onFocus={(e) => {
            setIsOpen(true);
            setIsFiltering(false);
            setActiveIndex(0);
            if (e.currentTarget.value) {
              e.currentTarget.select();
              selectAllOnMouseUpRef.current = true;
            }
          }}
          onMouseUp={(e) => {
            if (selectAllOnMouseUpRef.current) {
              e.preventDefault();
              selectAllOnMouseUpRef.current = false;
            }
          }}
          onChange={(e) => {
            const nextQuery = e.target.value;
            setIsEditingText(true);
            setSearchText(nextQuery);
            setIsOpen(true);
            setIsFiltering(true);
            setActiveIndex(0);
            const exact = resolveInput(nextQuery, options);
            onChange(exact ?? "");
            if (error) {
              clearError?.();
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          autoComplete="off"
          className={`w-full rounded-[var(--radius-sm)] border bg-[var(--color-card)] pr-8 text-[var(--color-foreground)] placeholder:text-[var(--color-muted-foreground)] focus:outline-2 focus:outline-offset-0 ${
            compact ? "h-9 pl-2.5 text-xs" : "h-9.5 pl-3 text-sm"
          } ${
            error
              ? "border-[var(--color-destructive)] focus:border-[var(--color-destructive)] focus:outline-[var(--color-destructive)]"
              : "border-[var(--color-border)] focus:border-[var(--color-ring)] focus:outline-[var(--color-ring)]"
          }`}
        />
        <button
          type="button"
          tabIndex={-1}
          aria-label={`Toggle ${listboxLabel}`}
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            if (isOpen) {
              setIsOpen(false);
              setIsFiltering(false);
            } else {
              setIsOpen(true);
              setIsFiltering(false);
              setActiveIndex(0);
              inputRef.current?.focus();
            }
          }}
          className="absolute inset-y-0 right-0 flex cursor-pointer items-center px-2.5 text-[var(--color-muted-foreground)] hover:text-[var(--color-foreground)]"
        >
          <ChevronDown
            className={`h-4 w-4 transition-transform ${
              isOpen ? "rotate-180" : ""
            }`}
            aria-hidden="true"
          />
        </button>
      </div>

      {isOpen && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label={listboxLabel}
          className="absolute z-20 mt-1 max-h-56 w-full overflow-y-auto rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-card)] py-1 shadow-[var(--shadow-lg)]"
        >
          {filteredOptions.length === 0 ? (
            <li className="px-3 py-2 text-xs text-[var(--color-muted-foreground)]">
              {emptyMessage}
            </li>
          ) : (
            filteredOptions.map((opt, idx) => {
              const isSelected = opt.value === value && !isEditingText;
              const isActive = idx === activeIndex;
              return (
                <li key={opt.value || "__empty__"} role="presentation">
                  <button
                    type="button"
                    id={`${id}-option-${opt.value || "empty"}`}
                    role="option"
                    tabIndex={-1}
                    aria-selected={isSelected}
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => selectOption(opt)}
                    onMouseEnter={() => setActiveIndex(idx)}
                    className={`flex w-full cursor-pointer items-center justify-between gap-2 px-3 py-1.5 text-left text-xs ${
                      isActive
                        ? "bg-[var(--color-accent-subtle)] text-[var(--color-accent-text)]"
                        : "text-[var(--color-foreground)] hover:bg-[var(--color-surface-subtle)]"
                    }`}
                  >
                    <span className="truncate">
                      {opt.code && (
                        <span className="mr-2 inline-block w-6 font-mono font-semibold text-[var(--color-primary)]">
                          {opt.code}
                        </span>
                      )}
                      {opt.displayLabel ?? opt.label}
                    </span>
                    {isSelected && (
                      <Check
                        className="h-3.5 w-3.5 shrink-0 text-[var(--color-accent-text)]"
                        aria-hidden="true"
                      />
                    )}
                  </button>
                </li>
              );
            })
          )}
        </ul>
      )}
    </div>
  );
}
