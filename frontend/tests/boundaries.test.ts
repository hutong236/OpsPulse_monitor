import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";

import { describe, expect, it } from "vitest";

function walk(directory: string): string[] {
  const entries = readdirSync(directory);
  const files: string[] = [];
  for (const entry of entries) {
    const path = join(directory, entry);
    if (statSync(path).isDirectory()) {
      files.push(...walk(path));
    } else {
      files.push(path);
    }
  }
  return files;
}

describe("frontend boundaries", () => {
  it("does not embed an identity switch, local login or the html prototype", () => {
    const files = walk(resolve("src")).filter((file) => !file.includes(`${join("src", "api", "generated")}`));
    const banned = ["身份切换", "mockLogin", "switchRole", "localStorage", "v-html", "prototype/"];

    expect(files.length).toBeGreaterThan(0);
    for (const file of files) {
      const text = readFileSync(file, "utf8");
      for (const word of banned) {
        expect(text, `${file} contains ${word}`).not.toContain(word);
      }
      expect(text, file).not.toMatch(/type="password"/);
    }
  });

  it("keeps the dev proxy on the api and health prefixes only", () => {
    const text = readFileSync(resolve("vite.config.ts"), "utf8");

    expect(text).toContain('"/api"');
    expect(text).toContain('"/health"');
    expect(text).not.toContain("prototype");
    expect(text).not.toContain("prometheus");
  });
});
