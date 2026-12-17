export type ApiErrorKind =
  | "unauthenticated"
  | "forbidden"
  | "conflict"
  | "network"
  | "http"
  | "invalid_response";

const UUID_TEXT = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  readonly code: string | null;
  readonly requestId: string | null;
  readonly details: Readonly<Record<string, unknown>>;

  constructor(init: {
    kind: ApiErrorKind;
    message: string;
    status: number | null;
    code: string | null;
    requestId: string | null;
    details?: Record<string, unknown>;
  }) {
    super(init.message);
    this.name = "ApiError";
    this.kind = init.kind;
    this.status = init.status;
    this.code = init.code;
    this.requestId = init.requestId;
    this.details = init.details ?? {};
  }
}

function asUuid(value: unknown): string | null {
  if (typeof value !== "string") return null;
  if (value.includes("\n") || value.includes("\r")) return null;
  const normalized = value.trim().toLowerCase();
  return UUID_TEXT.test(normalized) ? normalized : null;
}

export function readRequestId(headerValue: string | null, bodyValue: unknown): string | null {
  return asUuid(bodyValue) ?? asUuid(headerValue);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function copyDetails(value: unknown): Record<string, unknown> {
  if (!isRecord(value)) return {};
  const details: Record<string, unknown> = {};
  for (const key of Object.keys(value)) {
    if (key === "__proto__" || key === "constructor" || key === "prototype") continue;
    const item = value[key];
    if (item !== undefined) details[key] = item;
  }
  return details;
}

export function readCurrentVersion(details: Readonly<Record<string, unknown>>): number | null {
  if (!Object.hasOwn(details, "current_version")) return null;
  const value = details.current_version;
  return typeof value === "number" && Number.isInteger(value) ? value : null;
}

function kindForStatus(status: number): ApiErrorKind {
  if (status === 401) return "unauthenticated";
  if (status === 403) return "forbidden";
  if (status === 409) return "conflict";
  return "http";
}

function defaultMessage(status: number): string {
  if (status === 401) return "需要身份认证";
  if (status === 403) return "没有权限执行该操作";
  if (status === 409) return "资源版本冲突";
  return "请求失败";
}

export function parseApiError(input: {
  status: number;
  headerRequestId: string | null;
  bodyText: string;
}): ApiError {
  let parsed: unknown = null;
  if (input.bodyText) {
    try {
      parsed = JSON.parse(input.bodyText) as unknown;
    } catch {
      parsed = null;
    }
  }
  const record = isRecord(parsed) ? parsed : null;
  const code = record && typeof record.code === "string" ? record.code : null;
  const message =
    record && typeof record.message === "string" && record.message.trim()
      ? record.message
      : defaultMessage(input.status);
  return new ApiError({
    kind: kindForStatus(input.status),
    status: input.status,
    code,
    message,
    requestId: readRequestId(input.headerRequestId, record ? record.request_id : null),
    details: copyDetails(record ? record.details : null),
  });
}
