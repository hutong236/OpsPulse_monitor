import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

function readRepo(path: string): string {
  return readFileSync(resolve("..", path), "utf8");
}

describe("same-origin deploy config", () => {
  it("keeps nginx on an optional compose profile", () => {
    const text = readRepo("deploy/compose/compose.yaml");

    expect(text).toContain('profiles: ["frontend"]');
    expect(text).toContain("127.0.0.1:8080:80");
    expect(text).toContain("nginx:stable");
    expect(text).toContain("opspulse.compose.conf");
  });

  it("proxies api and health and falls back for history mode", () => {
    const host = readRepo("deploy/nginx/opspulse.conf");
    const compose = readRepo("deploy/nginx/opspulse.compose.conf");

    for (const text of [host, compose]) {
      expect(text).toContain("location /api/");
      expect(text).toContain("location /health/");
      expect(text).toContain("try_files $uri $uri/ /index.html;");
      expect(text).toContain("X-Content-Type-Options");
      expect(text).toContain("frame-ancestors 'none'");
      expect(text).not.toContain("Strict-Transport-Security");
      expect(text).not.toContain("unsafe-inline");
      expect(text).not.toContain("prototype");
    }
    expect(host).toContain("proxy_pass http://127.0.0.1:8000;");
    expect(compose).toContain("host.docker.internal:8000");
  });

  it("keeps HSTS out of the HTTP server files", () => {
    const https = readRepo("deploy/nginx/opspulse.https-headers.conf");

    expect(https).toContain("Strict-Transport-Security");
    expect(https).not.toContain("location /");
  });
});
