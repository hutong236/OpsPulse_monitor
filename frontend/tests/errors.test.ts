import { describe, expect, it } from "vitest";

import { parseApiError, readCurrentVersion, readRequestId } from "../src/api/errors";

const REQUEST_ID = "6d83a650-fac2-4b73-a069-ad74fe3d0a99";

describe("readRequestId", () => {
  it("prefers a valid body request id and normalizes it to lowercase", () => {
    expect(readRequestId("11111111-1111-4111-8111-111111111111", REQUEST_ID.toUpperCase())).toBe(
      REQUEST_ID,
    );
  });

  it("uses the response header when the body has no valid request id", () => {
    expect(readRequestId(`  ${REQUEST_ID.toUpperCase()}  `, "not-a-uuid")).toBe(REQUEST_ID);
  });

  it("rejects request ids that contain line breaks", () => {
    expect(readRequestId(`${REQUEST_ID}\n`, null)).toBeNull();
  });
});

describe("readCurrentVersion", () => {
  it("returns an integer current_version", () => {
    expect(readCurrentVersion({ current_version: 4 })).toBe(4);
  });

  it("ignores non-integer and inherited keys", () => {
    expect(readCurrentVersion({ current_version: 4.5 })).toBeNull();
    expect(readCurrentVersion({ __proto__: { current_version: 9 } })).toBeNull();
  });
});

describe("parseApiError", () => {
  it("maps 401 to unauthenticated and keeps the contract fields", () => {
    const error = parseApiError({
      status: 401,
      headerRequestId: REQUEST_ID,
      bodyText: JSON.stringify({
        code: "AUTH_REQUIRED",
        message: "需要身份认证",
        request_id: REQUEST_ID,
        details: {},
      }),
    });

    expect(error.kind).toBe("unauthenticated");
    expect(error.status).toBe(401);
    expect(error.code).toBe("AUTH_REQUIRED");
    expect(error.message).toBe("需要身份认证");
    expect(error.requestId).toBe(REQUEST_ID);
    expect(error.details).toEqual({});
  });

  it("maps 403 without copying unrelated body fields into the message", () => {
    const error = parseApiError({
      status: 403,
      headerRequestId: null,
      bodyText: JSON.stringify({
        code: "FORBIDDEN",
        message: "没有权限执行该操作",
        request_id: REQUEST_ID,
        details: { object_name: "hidden-resource" },
      }),
    });

    expect(error.kind).toBe("forbidden");
    expect(error.code).toBe("FORBIDDEN");
    expect(error.requestId).toBe(REQUEST_ID);
    expect(error.details).toEqual({ object_name: "hidden-resource" });
  });

  it("maps 409 and preserves details for the caller", () => {
    const error = parseApiError({
      status: 409,
      headerRequestId: REQUEST_ID,
      bodyText: JSON.stringify({
        code: "VERSION_CONFLICT",
        message: "事件已更新，请刷新后重试",
        request_id: REQUEST_ID,
        details: { current_version: 4 },
      }),
    });

    expect(error.kind).toBe("conflict");
    expect(error.code).toBe("VERSION_CONFLICT");
    expect(readCurrentVersion(error.details)).toBe(4);
  });

  it("keeps a 404 contract body as an http error", () => {
    const error = parseApiError({
      status: 404,
      headerRequestId: REQUEST_ID,
      bodyText: JSON.stringify({
        code: "NOT_FOUND",
        message: "资源不存在",
        request_id: REQUEST_ID,
        details: {},
      }),
    });

    expect(error.kind).toBe("http");
    expect(error.code).toBe("NOT_FOUND");
    expect(error.requestId).toBe(REQUEST_ID);
  });

  it("falls back to the header when the 401 body is not json", () => {
    const error = parseApiError({
      status: 401,
      headerRequestId: REQUEST_ID,
      bodyText: "nope",
    });

    expect(error.kind).toBe("unauthenticated");
    expect(error.code).toBeNull();
    expect(error.requestId).toBe(REQUEST_ID);
    expect(error.message).toBe("需要身份认证");
  });
});
