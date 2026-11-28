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
    <div className="relative flex-1 max-w-xl">
      <label htmlFor="contract-search" className="sr-only">
        Search by contract reference, title or supplier
      </label>
      <div className="relative flex items-center">
        <Search
          className="pointer-events-none absolute left-3 h-4 w-4 text-[#667085]"
          aria-hidden="true"
        />
        <input
          id="contract-search"
          type="search"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Search by contract reference, title or supplier"
          className="h-9.5 w-full rounded-lg bg-white pl-9 pr-9 text-sm text-[#1c2333] placeholder:text-[#667085] focus:outline-2 focus:outline-offset-0 focus:outline-[#7aa7ff]"
        />
        {value.length > 0 && (
          <button
            type="button"
            onClick={onClear}
            aria-label="Clear search"
            className="absolute right-2 rounded p-1 text-[#667085] hover:bg-slate-100 hover:text-[#1c2333] focus-visible:outline-2 focus-visible:outline-[#7aa7ff]"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        )}
      </div>

      {showMinLengthHint && (
        <p
          role="status"
          className="absolute left-0 top-10.5 z-20 rounded-md border border-[#e4e7ec] bg-white px-2.5 py-1 text-xs text-[#667085] shadow-md"
        >
          Type at least 2 characters
        </p>
      )}
    </div>
  );
}
