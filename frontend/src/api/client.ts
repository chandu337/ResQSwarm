/** Centralized HTTP client for the ResQSwarm FastAPI backend with Firebase Bearer Auth. */

const rawBase = import.meta.env.VITE_API_BASE_URL as string | undefined;
const API_BASE_URL = (rawBase ?? "").replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  token?: string;
  idempotencyKey?: string;
  signal?: AbortSignal;
  _retriedAfterRefresh?: boolean;
}

type TokenGetter = (forceRefresh?: boolean) => Promise<string | null>;
type UnauthorizedHandler = (status: number, detail: string) => Promise<void> | void;

let configuredGetToken: TokenGetter | null = null;
let configuredOnUnauthorized: UnauthorizedHandler | null = null;

export function configureApiAuth(handlers: {
  getAccessToken: TokenGetter | null;
  onUnauthorized: UnauthorizedHandler | null;
}): void {
  configuredGetToken = handlers.getAccessToken;
  configuredOnUnauthorized = handlers.onUnauthorized;
}

function extractErrorDetail(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string") {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      return detail
        .map((item) =>
          item && typeof item === "object" && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : JSON.stringify(item)
        )
        .join("; ");
    }
  }
  return fallback;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const {
    method = "GET",
    body,
    token,
    idempotencyKey,
    signal,
    _retriedAfterRefresh = false,
  } = options;

  const headers: Record<string, string> = {
    Accept: "application/json",
  };

  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const resolvedToken =
    token && token.trim()
      ? token.trim()
      : configuredGetToken
        ? await configuredGetToken(false)
        : null;

  if (resolvedToken && resolvedToken.trim()) {
    headers.Authorization = `Bearer ${resolvedToken.trim()}`;
  }

  if (idempotencyKey && idempotencyKey.trim()) {
    headers["Idempotency-Key"] = idempotencyKey.trim();
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  if (response.status === 401 && !_retriedAfterRefresh && configuredGetToken) {
    const refreshedToken = await configuredGetToken(true);
    if (refreshedToken && refreshedToken.trim()) {
      return apiRequest<T>(path, {
        ...options,
        token: refreshedToken.trim(),
        _retriedAfterRefresh: true,
      });
    }
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const detail = extractErrorDetail(
      parsed,
      response.statusText || `HTTP ${response.status}`
    );
    if (response.status === 401 || response.status === 403) {
      await configuredOnUnauthorized?.(response.status, detail);
    }
    throw new ApiError(response.status, detail);
  }

  return parsed as T;
}
