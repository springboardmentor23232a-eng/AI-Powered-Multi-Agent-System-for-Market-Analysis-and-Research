import { describe, expect, it } from "vitest";
import { computePriceProjection } from "./projection";

describe("computePriceProjection", () => {
  it("anchors Ridge ML projection bands at current holding price and advances business days", () => {
    const dates: string[] = [];
    const closes: number[] = [];
    const d = new Date("2026-07-01T00:00:00Z");
    let price = 100;
    while (dates.length < 90) {
      const day = d.getUTCDay();
      if (day !== 0 && day !== 6) {
        dates.push(d.toISOString().slice(0, 10));
        price = Number((price * (1 + ((dates.length % 5) - 1.8) * 0.004)).toFixed(2));
        closes.push(price);
      }
      d.setUTCDate(d.getUTCDate() + 1);
    }

    const proj = computePriceProjection(dates, closes, 10, 0.25);
    expect(proj).not.toBeNull();
    expect(proj!.modelName).toContain("Ridge ML");
    expect(proj!.currentHoldingPrice).toBe(closes[closes.length - 1]);
    expect(proj!.futureDates).toHaveLength(11);
    expect(proj!.holdingLine.every((v) => v === proj!.currentHoldingPrice)).toBe(true);
    expect(proj!.upper2Sigma[10]).toBeGreaterThan(proj!.upper1Sigma[10]);
    expect(proj!.upper1Sigma[10]).toBeGreaterThan(proj!.medianPath[10]);
    expect(proj!.medianPath[10]).toBeGreaterThan(proj!.lower1Sigma[10]);
    expect(proj!.lower1Sigma[10]).toBeGreaterThan(proj!.lower2Sigma[10]);
  });

  it("returns null for insufficient series", () => {
    expect(computePriceProjection(["2026-12-04"], [100], 10)).toBeNull();
  });
});
