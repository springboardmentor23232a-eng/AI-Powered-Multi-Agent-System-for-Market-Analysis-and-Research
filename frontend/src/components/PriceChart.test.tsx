import { describe, expect, it } from "vitest";
import { renderToString } from "react-dom/server";
import PriceChart, { type PriceRow } from "./PriceChart";

describe("PriceChart component", () => {
  const sampleRows: PriceRow[] = [
    { date: "2026-11-01", open: 1000, high: 1020, low: 990, close: 1010, volume: 50000 },
    { date: "2026-11-02", open: 1010, high: 1040, low: 1005, close: 1035, volume: 65000 },
    { date: "2026-11-03", open: 1035, high: 1050, low: 1020, close: 1045, volume: 45000 },
    { date: "2026-11-04", open: 1045, high: 1060, low: 1030, close: 1025, volume: 70000 },
    { date: "2026-11-05", open: 1025, high: 1070, low: 1020, close: 1065, volume: 80000 },
  ];

  it("renders the SVG chart container and ticker label properly", () => {
    const html = renderToString(
      <PriceChart
        rows={sampleRows}
        range="1W"
        onRangeChange={() => {}}
        ticker="BAJFINANCE"
      />
    );
    expect(html).toContain("BAJFINANCE");
    expect(html).toContain("NSE Daily Close");
    expect(html).toContain("viewBox=\"0 0 1000 300\"");
  });

  it("renders valid SVG polyline and polygon points with purely numeric coordinates and zero percent signs", () => {
    const html = renderToString(
      <PriceChart
        rows={sampleRows}
        range="1W"
        onRangeChange={() => {}}
        ticker="BAJFINANCE"
      />
    );

    // Verify polyline exists
    expect(html).toContain("<polyline");
    // Extract points attribute
    const polylineMatch = html.match(/<polyline[^>]*points="([^"]+)"/);
    expect(polylineMatch).not.toBeNull();
    const pointsStr = polylineMatch![1];

    // SVG polyline points MUST NOT contain invalid '%' characters
    expect(pointsStr).not.toContain("%");

    // Coordinates should match standard "x,y x,y" pattern
    const coordinatePairs = pointsStr.trim().split(" ");
    expect(coordinatePairs.length).toBe(sampleRows.length);
    for (const pair of coordinatePairs) {
      const [x, y] = pair.split(",").map(Number);
      expect(Number.isFinite(x)).toBe(true);
      expect(Number.isFinite(y)).toBe(true);
    }
  });

  it("handles loading state cleanly", () => {
    const html = renderToString(
      <PriceChart
        rows={[]}
        range="1Y"
        onRangeChange={() => {}}
        loading={true}
        ticker="BAJFINANCE"
      />
    );
    expect(html).toContain("Loading price series for BAJFINANCE");
  });

  it("handles empty rows cleanly without crashing", () => {
    const html = renderToString(
      <PriceChart
        rows={[]}
        range="1Y"
        onRangeChange={() => {}}
        loading={false}
        ticker="BAJFINANCE"
      />
    );
    expect(html).toContain("No historical price bars available for this timeframe.");
  });
});

