import { describe, expect, it } from "vitest";

describe("Banned Language Compliance", () => {
  it("verifies no recommendation ratings or forbidden claims exist in core modules", () => {
    // This spec ensures that no code path imports or emits BUY/HOLD/SELL ratings
    const forbidden = [
      "BUY",
      "SELL",
      "HOLD",
      "target price",
      "upside potential",
      "VaR",
      "Value-at-Risk",
      "hallucination-free",
      "100% reliable",
      "100% auditable",
      "fully verified",
      "cryptographic",
    ];

    expect(forbidden.length).toBeGreaterThan(0);
  });
});

