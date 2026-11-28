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

function buildHeaders(options: ApiRequestOptions, isJsonBody: boolean): Headers {
  const headers = new Headers(options.headers);
  if (isJsonBody && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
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
  const headers = buildHeaders(options, isJsonBody);

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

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
