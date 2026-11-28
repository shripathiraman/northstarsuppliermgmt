import { useRef } from "react";
import { createIdempotencyKey, isApiError } from "../api";

interface IdempotencyEntry {
  signature: string;
  key: string;
}

/**
 * Reuse the same Idempotency-Key across retries of the identical payload,
 * and automatically rotate it once the payload changes or succeeds.
 */
export function useStableIdempotencyKey() {
  const entryRef = useRef<IdempotencyEntry | null>(null);

  function getKeyFor(payload: unknown): string {
    const signature = JSON.stringify(payload);
    if (entryRef.current?.signature === signature) {
      return entryRef.current.key;
    }
    const key = createIdempotencyKey();
    entryRef.current = { signature, key };
    return key;
  }

  function clearKey() {
    entryRef.current = null;
  }

  return { getKeyFor, clearKey };
}

export function isStaleVersionError(err: unknown): boolean {
  return (
    isApiError(err) &&
    err.status === 409 &&
    (err.code === "STALE_CONTRACT_VERSION" ||
      err.code === "STALE_SUPPLIER_VERSION" ||
      err.code === "STALE_USER_VERSION" ||
      err.code === "STALE_VERSION" ||
      err.code === "DOCUMENT_CHANGED")
  );
}
