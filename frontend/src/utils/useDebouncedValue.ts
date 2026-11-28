import { useEffect, useState } from "react";

/** Debounces search text and manages server-side page and pageSize state. */
export function usePagedSearch(initialPageSize = 25, delayMs = 250) {
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(initialPageSize);

  useEffect(() => {
    const timer = setTimeout(() => {
      const trimmed = search.trim();
      setDebouncedSearch((prev) => {
        if (prev !== trimmed) {
          setPage(1);
        }
        return trimmed;
      });
    }, delayMs);
    return () => clearTimeout(timer);
  }, [search, delayMs]);

  return {
    search,
    setSearch,
    debouncedSearch,
    page,
    setPage,
    pageSize,
    setPageSize,
  };
}
