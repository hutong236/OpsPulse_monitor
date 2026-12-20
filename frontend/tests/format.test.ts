import { describe, expect, it } from "vitest";

import { formatDateTime, formatNumber, formatPercent } from "../src/lib/format";

describe("format helpers", () => {
  it("formats ISO date times and falls back on invalid input", () => {
    expect(formatDateTime("2026-12-20T08:30:05+00:00")).toMatch(
      /^\d{4}\/\d{2}\/\d{2} \d{2}:\d{2}:\d{2}$/,
    );
    expect(formatDateTime(null)).toBe("—");
    expect(formatDateTime("not-a-date")).toBe("—");
    expect(formatDateTime(undefined)).toBe("—");
  });

  it("converts to the requested business time zone", () => {
    const utc = "2026-12-20T20:00:00+00:00";
    expect(formatDateTime(utc, "Asia/Shanghai")).toMatch(/2026\/12\/21/);
    expect(formatDateTime(utc, "UTC")).toMatch(/2026\/12\/20/);
    // 无效时区回退到本地渲染，不抛错
    expect(formatDateTime(utc, "Not/AZone")).toMatch(/^\d{4}\/\d{2}\/\d{2}/);
  });

  it("formats numbers and percentages with zero-denominator placeholders", () => {
    expect(formatNumber(12345)).toBe("12,345");
    expect(formatNumber(null)).toBe("—");
    expect(formatPercent(0.2567)).toBe("25.67%");
    expect(formatPercent(1)).toBe("100%");
    expect(formatPercent(null)).toBe("暂无数据");
  });
});
