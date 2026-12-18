import type { components } from "./generated/openapi";
import { ApiError, parseApiError, readRequestId } from "./errors";

export type HealthLive = components["schemas"]["HealthLive"];

export type Method = "GET" | "HEAD" | "POST" | "PUT" | "PATCH" | "DELETE";

export interface RequestOptions {
  method?: Method;
  body?: unknown;
  headers?: HeadersInit;
  signal?: AbortSignal;
  idempotencyKey?: string;
  csrfToken?: string | null;
}

export interface ApiClientOptions {
  fetchImpl?: typeof fetch;
  origin?: string;
  csrfToken?: () => string | null;
  timeoutMs?: number;
  onUnauthenticated?: (error: ApiError) => void;
}

export interface ApiClient {
  request<T>(path: string, init?: RequestOptions): Promise<T>;
  getHealthLive(signal?: AbortSignal): Promise<HealthLive>;
}

const SAFE_METHODS = new Set<Method>(["GET", "HEAD"]);

function skipsUnauthenticatedRedirect(path: string): boolean {
  const pathname = path.split("?")[0];
  return (
    pathname === "/api/v1/auth/login" ||
    pathname === "/api/v1/auth/csrf" ||
    pathname === "/api/v1/auth/me"
  );
}

function rejectedPath(): ApiError {
  return new ApiError({
    kind: "http",
    message: "客户端只允许同域 /api 与 /health",
    status: null,
    code: null,
    requestId: null,
  });
}

export function normalizeApiPath(path: string): string {
  if (!path.startsWith("/")) throw rejectedPath();
  const url = new URL(path, "http://opspulse.local");
  if (url.origin !== "http://opspulse.local") throw rejectedPath();
  const { pathname } = url;
  const allowed =
    pathname === "/api" ||
    pathname.startsWith("/api/") ||
    pathname === "/health" ||
    pathname.startsWith("/health/");
  if (!allowed) throw rejectedPath();
  return `${pathname}${url.search}`;
}

function networkError(message: string): ApiError {
  return new ApiError({
    kind: "network",
    message,
    status: null,
    code: null,
    requestId: null,
  });
}

export function createApiClient(options: ApiClientOptions = {}): ApiClient {
  const origin = options.origin ?? "";
  const timeoutMs = options.timeoutMs ?? 10_000;

  function currentFetch(): typeof fetch {
    return options.fetchImpl ?? globalThis.fetch.bind(globalThis);
  }

  function buildHeaders(method: Method, init: RequestOptions | undefined): Headers {
    const headers = new Headers(init?.headers);
    const incoming = headers.get("X-Request-ID");
    if (incoming !== null) {
      const normalized = readRequestId(incoming, null);
      if (normalized === null) headers.delete("X-Request-ID");
      else headers.set("X-Request-ID", normalized);
    }
    if (!SAFE_METHODS.has(method)) {
      if (init?.body !== undefined) headers.set("content-type", "application/json");
      const token = init?.csrfToken !== undefined ? init.csrfToken : (options.csrfToken?.() ?? null);
      if (token) headers.set("X-CSRF-Token", token);
      if (init?.idempotencyKey) headers.set("Idempotency-Key", init.idempotencyKey);
    }
    return headers;
  }

  async function readBody<T>(response: Response): Promise<T> {
    const headerRequestId = response.headers.get("X-Request-ID");
    if (response.type === "opaqueredirect" || (response.status >= 300 && response.status < 400)) {
      throw new ApiError({
        kind: "http",
        message: "响应被重定向，客户端未跟随",
        status: response.status === 0 ? null : response.status,
        code: null,
        requestId: readRequestId(headerRequestId, null),
      });
    }
    if (response.status === 204) return undefined as T;
    const bodyText = await response.text();
    if (!response.ok) {
      const error = parseApiError({ status: response.status, headerRequestId, bodyText });
      throw error;
    }
    if (!bodyText) return undefined as T;
    try {
      return JSON.parse(bodyText) as T;
    } catch {
      throw new ApiError({
        kind: "invalid_response",
        message: "成功响应不是 JSON",
        status: response.status,
        code: null,
        requestId: readRequestId(headerRequestId, null),
      });
    }
  }

  async function request<T>(path: string, init?: RequestOptions): Promise<T> {
    const normalized = normalizeApiPath(path);
    const method = init?.method ?? "GET";
    const callerSignal = init?.signal;
    if (callerSignal?.aborted) throw networkError("请求已取消");
    const attempts = SAFE_METHODS.has(method) ? 2 : 1;
    const body =
      init?.body === undefined || SAFE_METHODS.has(method) ? undefined : JSON.stringify(init.body);
    for (let attempt = 0; attempt < attempts; attempt += 1) {
      const timeoutSignal = AbortSignal.timeout(timeoutMs);
      const signal = callerSignal ? AbortSignal.any([callerSignal, timeoutSignal]) : timeoutSignal;
      try {
        const response = await currentFetch()(`${origin}${normalized}`, {
          method,
          headers: buildHeaders(method, init),
          body,
          credentials: "same-origin",
          redirect: "manual",
          signal,
        });
        return await readBody<T>(response);
      } catch (error) {
        if (error instanceof ApiError) {
          if (error.kind === "unauthenticated" && !skipsUnauthenticatedRedirect(normalized)) {
            options.onUnauthenticated?.(error);
          }
          throw error;
        }
        if (callerSignal?.aborted) throw networkError("请求已取消");
      }
    }
    throw networkError("网络不可达");
  }

  async function getHealthLive(signal?: AbortSignal): Promise<HealthLive> {
    const body = await request<HealthLive>("/health/live", signal ? { signal } : undefined);
    if (!body || body.status !== "ok") {
      throw new ApiError({
        kind: "invalid_response",
        message: "存活探针状态无效",
        status: 200,
        code: null,
        requestId: null,
      });
    }
    return body;
  }

  return { request, getHealthLive };
}
