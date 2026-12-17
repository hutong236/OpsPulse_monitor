import { describe, expect, it, vi } from "vitest";

import { createApiClient } from "../src/api/client";

const REQUEST_ID = "87a0713d-b06b-40ba-8309-b5f8fbbbbb04";

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", ...headers },
  });
}

describe("createApiClient", () => {
  it("loads the live probe from the same-origin health path", async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
      expect(String(input)).toBe("/health/live");
      return jsonResponse(200, { status: "ok" }, { "X-Request-ID": REQUEST_ID });
    });
    const client = createApiClient({ fetchImpl });

    await expect(client.getHealthLive()).resolves.toEqual({ status: "ok" });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("rejects paths that normalize outside /api and /health", async () => {
    const fetchImpl = vi.fn();
    const client = createApiClient({ fetchImpl });

    await expect(client.request("/api/../secret")).rejects.toMatchObject({ kind: "http" });
    await expect(client.request("https://prom.example/api/v1/rules")).rejects.toMatchObject({
      kind: "http",
    });
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("does not follow redirects", async () => {
    const fetchImpl = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      expect(init?.redirect).toBe("manual");
      return new Response(null, { status: 302, headers: { location: "https://evil.example" } });
    });
    const client = createApiClient({ fetchImpl });

    await expect(client.request("/health/live")).rejects.toMatchObject({
      kind: "http",
      status: 302,
    });
  });

  it("parses a real 404 error contract and the request id header", async () => {
    const fetchImpl = vi.fn(async () =>
      jsonResponse(
        404,
        {
          code: "NOT_FOUND",
          message: "资源不存在",
          request_id: REQUEST_ID,
          details: {},
        },
        { "X-Request-ID": REQUEST_ID },
      ),
    );
    const client = createApiClient({ fetchImpl });

    await expect(client.request("/api/v1/missing")).rejects.toMatchObject({
      kind: "http",
      status: 404,
      code: "NOT_FOUND",
      requestId: REQUEST_ID,
    });
  });

  it("classifies 401, 403 and 409 without retrying them", async () => {
    const cases = [
      { status: 401, kind: "unauthenticated", code: "AUTH_REQUIRED" },
      { status: 403, kind: "forbidden", code: "FORBIDDEN" },
      { status: 409, kind: "conflict", code: "VERSION_CONFLICT" },
    ];
    for (const item of cases) {
      const fetchImpl = vi.fn(async () =>
        jsonResponse(item.status, {
          code: item.code,
          message: "失败",
          request_id: REQUEST_ID,
          details: item.status === 409 ? { current_version: 4 } : {},
        }),
      );
      const client = createApiClient({ fetchImpl });
      await expect(client.request("/api/v1/events/1")).rejects.toMatchObject({
        kind: item.kind,
        code: item.code,
        requestId: REQUEST_ID,
      });
      expect(fetchImpl).toHaveBeenCalledTimes(1);
    }
  });

  it("retries an idempotent GET once after a network failure", async () => {
    const fetchImpl = vi
      .fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>()
      .mockRejectedValueOnce(new TypeError("failed to fetch"))
      .mockResolvedValueOnce(jsonResponse(200, { status: "ok" }));
    const client = createApiClient({ fetchImpl });

    await expect(client.getHealthLive()).resolves.toEqual({ status: "ok" });
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("does not replay a failed write", async () => {
    const fetchImpl = vi.fn(async () => {
      throw new TypeError("failed to fetch");
    });
    const client = createApiClient({ fetchImpl });

    await expect(client.request("/api/v1/events", { method: "POST", body: { title: "x" } })).rejects.toMatchObject({
      kind: "network",
    });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("does not retry when the caller already aborted", async () => {
    const controller = new AbortController();
    const fetchImpl = vi.fn(async () => {
      controller.abort();
      throw Object.assign(new Error("aborted"), { name: "AbortError" });
    });
    const client = createApiClient({ fetchImpl });

    await expect(client.request("/health/live", { signal: controller.signal })).rejects.toMatchObject({
      kind: "network",
      message: "请求已取消",
    });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("forwards a csrf token and idempotency key only on writes", async () => {
    const fetchImpl = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      expect(headers.get("X-CSRF-Token")).toBe("csrf-token");
      expect(headers.get("Idempotency-Key")).toBe("intent-1");
      expect(init?.credentials).toBe("same-origin");
      expect(init?.body).toBe(JSON.stringify({ name: "synthetic" }));
      return jsonResponse(201, { id: "1" });
    });
    const client = createApiClient({ fetchImpl, csrfToken: () => "csrf-token" });

    await expect(
      client.request("/api/v1/resources", {
        method: "POST",
        body: { name: "synthetic" },
        idempotencyKey: "intent-1",
      }),
    ).resolves.toEqual({ id: "1" });
  });

  it("does not invent a csrf token", async () => {
    const fetchImpl = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      expect(new Headers(init?.headers).has("X-CSRF-Token")).toBe(false);
      return jsonResponse(200, { status: "ok" });
    });
    const client = createApiClient({ fetchImpl, csrfToken: () => null });

    await client.request("/api/v1/resources", { method: "POST", body: { name: "synthetic" } });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("forwards only a valid request id", async () => {
    const seen: Array<string | null> = [];
    const fetchImpl = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      seen.push(new Headers(init?.headers).get("X-Request-ID"));
      return jsonResponse(200, { status: "ok" });
    });
    const client = createApiClient({ fetchImpl });

    await client.request("/health/live", { headers: { "X-Request-ID": REQUEST_ID.toUpperCase() } });
    await client.request("/health/live", { headers: { "X-Request-ID": "injected\nvalue" } });

    expect(seen).toEqual([REQUEST_ID, null]);
  });

  it("rejects a live probe whose status is not ok", async () => {
    const fetchImpl = vi.fn(async () => jsonResponse(200, { status: "unavailable" }));
    const client = createApiClient({ fetchImpl });

    await expect(client.getHealthLive()).rejects.toMatchObject({ kind: "invalid_response" });
  });
});
