import { describe, expect, it } from "vitest";
import { fiscalYearRange, formatPeerMetric, isTerminal, num, pct, shortDate } from "./format";

describe("format helpers", () => {
  it("formats percentages and handles missing values", () => {
    expect(pct(0.1234)).toBe("12.3%");
    expect(pct(null)).toBe("n/a");
    expect(num(undefined)).toBe("n/a");
  });
  it("formats dates and status", () => {
    expect(shortDate("2026-11-02T10:00:00Z")).toBe("2026-11-02");
    expect(shortDate(null)).toBe("undated");
    expect(isTerminal("running")).toBe(false);
    expect(isTerminal("partial")).toBe(true);
  });
  it("formats peer metrics with the correct units", () => {
    expect(formatPeerMetric("net_margin", 0.125)).toBe("12.5%");
    expect(formatPeerMetric("roe", 0.2)).toBe("20.0%");
    expect(formatPeerMetric("debt_to_equity", 0.375)).toBe("0.38");
  });
  it("formats fiscal-year CAGR ranges", () => {
    expect(fiscalYearRange(2021, 2025)).toBe("FY2021 to FY2025");
    expect(fiscalYearRange(null, null)).toBe("Unavailable");
  });
});
