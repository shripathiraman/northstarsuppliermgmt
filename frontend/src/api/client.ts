export const API_BASE_URL = "/api/v1";

export interface ApiErrorDetail {
  field: string;
  issue: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: ApiErrorDetail[];
  };
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: ApiErrorDetail[];

  constructor(
    status: number,
    code: string,
    message: string,
    details: ApiErrorDetail[] = [],
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function isApiError(err: unknown): err is ApiError {
  return (
    err instanceof ApiError ||
    (err instanceof Error &&
      "status" in err &&
      "code" in err &&
      typeof (err as { code?: unknown }).code === "string" &&
      Array.isArray((err as { details?: unknown }).details))
  );
}

const TOKEN_STORAGE_KEY = "northstar_access_token";

function readStoredToken(): string | null {
  try {
    return typeof window !== "undefined"
      ? window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
      : null;
  } catch {
    return null;
  }
}

function writeStoredToken(token: string | null): void {
  try {
    if (typeof window === "undefined") return;
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors in restricted contexts
  }
}

let inMemoryToken: string | null = readStoredToken();
let unauthorizedHandler: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryToken = token;
  writeStoredToken(token);
}

export function getAccessToken(): string | null {
  if (!inMemoryToken) {
    inMemoryToken = readStoredToken();
  }
  return inMemoryToken;
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export interface ApiRequestOptions extends RequestInit {
  skipAuth?: boolean;
  idempotencyKey?: string;
  ifMatch?: string | number | null;
}

export interface RequestConcurrencyMeta {
  idempotencyKey?: string;
  ifMatch?: string | number | null;
}

let pendingConcurrencyMeta: RequestConcurrencyMeta | null = null;
let lastResponseVersion: number | null = null;

export function createIdempotencyKey(): string {
  if (
    typeof globalThis.crypto !== "undefined" &&
    typeof globalThis.crypto.randomUUID === "function"
  ) {
    return globalThis.crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

export function withRequestConcurrency<T>(
  meta: RequestConcurrencyMeta,
  fn: () => Promise<T>,
): Promise<T> {
  const previous = pendingConcurrencyMeta;
  pendingConcurrencyMeta = meta;
  try {
    return fn();
  } finally {
    pendingConcurrencyMeta = previous;
  }
}

export function getLastResponseVersion(): number | null {
  return lastResponseVersion;
}

function parseEtagVersion(etag: string | null): number | null {
  if (!etag) return null;
  const cleaned = etag.trim().replace(/^W\//, "").replace(/^"|"$/g, "");
  if (!/^\d+$/.test(cleaned)) return null;
  const parsed = Number(cleaned);
  return Number.isSafeInteger(parsed) && parsed >= 1 ? parsed : null;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  try {
    const data = (await response.json()) as Partial<ApiErrorEnvelope>;
    if (data?.error) {
      return new ApiError(
        response.status,
        data.error.code || "HTTP_ERROR",
        data.error.message || response.statusText || "Request failed.",
        data.error.details ?? [],
      );
    }
  } catch {
    // Non-JSON error body
  }
  return new ApiError(
    response.status,
    "HTTP_ERROR",
    response.statusText || "Request failed.",
    [],
  );
}

function buildHeaders(
  options: ApiRequestOptions,
  isJsonBody: boolean,
  concurrencyMeta: RequestConcurrencyMeta | null = null,
): Headers {
  const headers = new Headers(options.headers);
  if (isJsonBody && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const idempotencyKey =
    options.idempotencyKey ?? concurrencyMeta?.idempotencyKey;
  if (idempotencyKey && !headers.has("Idempotency-Key")) {
    headers.set("Idempotency-Key", idempotencyKey);
  }
  const ifMatch = options.ifMatch ?? concurrencyMeta?.ifMatch;
  if (ifMatch !== undefined && ifMatch !== null && !headers.has("If-Match")) {
    headers.set("If-Match", `"${String(ifMatch).replace(/^"|"$/g, "")}"`);
  }
  const token = getAccessToken();
  if (!options.skipAuth && token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return headers;
}

export async function apiFetch<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const isJsonBody =
    options.body !== undefined && !(options.body instanceof FormData);
  const concurrencyMeta = pendingConcurrencyMeta;
  pendingConcurrencyMeta = null;
  const headers = buildHeaders(options, isJsonBody, concurrencyMeta);

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  lastResponseVersion = parseEtagVersion(response.headers?.get?.("ETag") ?? null);

  if (!response.ok) {
    const err = await parseErrorResponse(response);
    if (response.status === 401 && !options.skipAuth) {
      setAccessToken(null);
      unauthorizedHandler?.();
    }
    throw err;
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

function extractFileName(contentDisposition: string | null): string | null {
  if (!contentDisposition) return null;
  const match = /filename\*?=(?:UTF-8''|"?)([^";\n]+)"?/i.exec(
    contentDisposition,
  );
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

export interface FileStreamResult {
  blob: Blob;
  contentType: string;
  fileName: string | null;
}

export async function apiFetchBlob(path: string): Promise<FileStreamResult> {
  const headers = buildHeaders({}, false);
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "GET",
    headers,
  });

  if (!response.ok) {
    const err = await parseErrorResponse(response);
    if (response.status === 401) {
      setAccessToken(null);
      unauthorizedHandler?.();
    }
    throw err;
  }

  const blob = await response.blob();
  const contentType =
    response.headers.get("Content-Type") || blob.type || "application/octet-stream";
  const fileName = extractFileName(response.headers.get("Content-Disposition"));
  return { blob, contentType, fileName };
}
