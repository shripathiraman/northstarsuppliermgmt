import { Search, X } from "lucide-react";

interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
  onClear: () => void;
}

export function SearchBar({ value, onChange, onClear }: SearchBarProps) {
  const trimmedLength = value.trim().length;
  const showMinLengthHint = trimmedLength === 1;

  return (
    <div className="relative w-full max-w-xl">
      <label htmlFor="contract-search" className="sr-only">
        Search by contract reference, title or supplier
      </label>
      <div className="relative flex items-center">
        <Search
          className="pointer-events-none absolute left-3 h-4 w-4 text-(--color-muted-foreground)"
          aria-hidden="true"
        />
        <input
          id="contract-search"
          type="search"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Search by contract reference, title or supplier"
          className="h-9.5 w-full rounded-sm border border-(--color-border) bg-(--color-surface-subtle) pl-9 pr-9 text-sm text-(--color-foreground) placeholder:text-(--color-muted-foreground) focus:border-(--color-ring) focus:bg-(--color-card) focus:outline-2 focus:outline-offset-0 focus:outline-(--color-ring)"
        />
        {value.length > 0 && (
          <button
            type="button"
            onClick={onClear}
            aria-label="Clear search"
            className="absolute right-2 cursor-pointer rounded-sm p-1 text-(--color-muted-foreground) hover:bg-(--color-muted) hover:text-(--color-foreground) focus-visible:outline-2 focus-visible:outline-(--color-ring)"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        )}
      </div>

      {showMinLengthHint && (
        <p
          role="status"
          className="absolute left-0 top-10.5 z-20 rounded-sm border border-(--color-border) bg-(--color-card) px-2.5 py-1 text-xs text-(--color-muted-foreground) shadow-lg"
        >
          Type at least 2 characters
        </p>
      )}
    </div>
  );
}
