import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { AgentOutput, Claim, FundamentalData, NewsData, RiskData, TaskDetail, TechnicalData } from "../api/types";
import { ResearchReportView } from "./ResearchReportView";

const baseDetail: TaskDetail = {
  task_id: "12345678-abcd-ef01-2345-6789abcdef01",
  ticker: "RELIANCE",
  company_name: "Reliance Industries Limited",
  market: "NSE",
  period: "1Y",
  requested_period: "1Y",
  as_of: "2026-11-28",
  status: "completed",
  created_at: "2026-11-30T10:00:00Z",
  completed_at: "2026-11-30T10:01:00Z",
  latency_ms: 4200,
  tokens_used: 0,
  error: null,
  agents: [],
  evidence: { total: 4, verified: 4, percent: 100 },
};

const sampleMarkdown = [
  "# Research Report: Reliance Industries Limited (RELIANCE)",
  "",
  "Market: NSE · Period: 1Y · Generated: 2026-11-30 10:01 UTC · Price data as of last completed session (2026-11-28)",
  "Price data retrieved at 2026-11-30 15:31 IST.",
  "",
  "## Company Overview",
  "",
  "- Company name: Reliance Industries Limited `[FACT · c_name]`",
  "- Sector: Energy `[FACT · c_sector]`",
  "- Industry: Oil & Gas Refining & Marketing `[FACT · c_ind]`",
  "- Market capitalisation: 19,50,000,000,000 `[FACT · c_mcap]`",
  "- Currency: INR `[FACT · c_curr]`",
  "",
  "## Sources",
  "",
  "| Type | Source | As of | Retrieved (IST) | Hash |",
  "|---|---|---|---|---|",
  "| price | [Yahoo Finance RELIANCE.NS](https://finance.yahoo.com/quote/RELIANCE.NS) | 2026-11-28 | 2026-11-30 15:31 IST | `abc1234567` |",
  "| news | [Economic Times](https://economictimes.indiatimes.com/reliance) | 2026-11-27 | 2026-11-30 15:31 IST | `def8901234` |",
].join("\n");

const sampleClaims: Claim[] = [
  { claim_id: "c_name", agent: "fundamental", type: "FACT", text: "Company name: Reliance Industries Limited", evidence: {}, verified: true, note: null },
  { claim_id: "c_rev", agent: "fundamental", type: "CALCULATED", text: "Revenue growth FY2025-FY2026: 11.11%", evidence: {}, verified: true, note: null },
  { claim_id: "c_vol", agent: "risk", type: "CALCULATED", text: "Annualized volatility: 22.40%", evidence: {}, verified: true, note: null },
  { claim_id: "c_dd", agent: "risk", type: "CALCULATED", text: "Max drawdown: -14.20% (peak 2026-07-10 to trough 2026-09-02, recovered)", evidence: {}, verified: true, note: null },
];

const sampleFundamental: AgentOutput<FundamentalData> = {
  agent: "fundamental",
  status: "success",
  attempts: 1,
  error: null,
  limitations: ["Peer comparison limited to 3 domestic peers"],
  data: {
    metrics: { revenue_growth: 0.1111, net_income_growth: 0.154, gross_margin: 0.34, operating_margin: 0.16, net_margin: 0.085, roe: 0.105, free_cash_flow: 45000000000, cash_conversion: 0.92, debt_to_equity: 0.42, current_ratio: 1.18, pe: 24.5, pb: 2.3 },
    historical_rows: [
      { year: 2025, revenue: 9000000000000, net_income: 700000000000, revenue_yoy: 0.08, net_income_yoy: 0.09, net_margin: 0.078 },
      { year: 2026, revenue: 10000000000000, net_income: 850000000000, revenue_yoy: 0.1111, net_income_yoy: 0.154, net_margin: 0.085 },
    ],
    trend: {},
    signal: "bullish",
    summary: "Revenue and net income expanded YoY with healthy cash conversion.",
  },
};

const sampleTechnical: AgentOutput<TechnicalData> = {
  agent: "technical",
  status: "success",
  attempts: 1,
  error: null,
  limitations: [],
  data: {
    indicators: { last_close: 1325.4, sma20: 1310, ema20: 1312, sma50: 1295, sma200: 1260, rsi14: 58.2, macd: 6.4, macd_signal: 4.9, total_return: 0.124, volatility: 0.224 },
    conditions: ["Close is above SMA 50", "SMA 50 is above SMA 200"],
    signal: "bullish",
    summary: "Upward trend above 50-day and 200-day moving averages.",
    chart: {
      dates: ["2026-11-26", "2026-11-27", "2026-11-28"],
      close: [1305, 1315, 1325.4],
      sma50: [1290, 1292, 1295],
      sma200: [1258, 1259, 1260],
      rsi14: [55, 56.5, 58.2],
      macd: [5.1, 5.8, 6.4],
      macd_signal: [4.2, 4.5, 4.9],
    },
  },
};

const sampleNews: AgentOutput<NewsData> = {
  agent: "news",
  status: "success",
  attempts: 1,
  error: null,
  limitations: [],
  data: {
    signal: "neutral",
    summary: "Mixed media coverage around refining margins.",
    items: [
      { title: "Reliance expands retail footprint", url: "https://economictimes.indiatimes.com/reliance", published_at: "2026-11-27T08:00:00Z", sentiment: "positive", event_type: "expansion", publisher: "Economic Times", source_tier: "secondary" },
    ],
  },
};

const sampleRisk: AgentOutput<RiskData> = {
  agent: "risk",
  status: "success",
  attempts: 1,
  error: null,
  limitations: [],
  data: {
    volatility_annualized: 0.224,
    max_drawdown: -0.142,
    risks: ["Refining margin cyclicality"],
    scenarios: ["Crude spike compresses downstream margins"],
    stale_or_missing: [],
    contradictions: [],
    summary: "Moderate volatility with recovered drawdown.",
  },
};

describe("ResearchReportView institutional publication", () => {
  it("renders all 11 institutional sections, clickable source links, SVG chart, and evidence ledger", () => {
    const html = renderToStaticMarkup(
      <ResearchReportView
        detail={baseDetail}
        reportMarkdown={sampleMarkdown}
        claims={sampleClaims}
        contradictions={[]}
        fundamental={sampleFundamental}
        technical={sampleTechnical}
        news={sampleNews}
        risk={sampleRisk}
      />
    );

    expect(html).toContain("Reliance Industries Limited (RELIANCE)");
    expect(html).toContain("1. Executive Summary");
    expect(html).toContain("2. Company Overview");
    expect(html).toContain("3. Fundamental Analysis");
    expect(html).toContain("4. Technical Analysis");
    expect(html).toContain("5. News and Corporate Events");
    expect(html).toContain("6. Risk Assessment");
    expect(html).toContain("7. Conflicting Findings");
    expect(html).toContain("8. Data Limitations and Uncertainty");
    expect(html).toContain("9. Sources and Methodology");
    expect(html).toContain("10. Evidence Appendix &amp; Claims Ledger");
    expect(html).toContain("REGULATORY DISCLAIMER");
    expect(html).toContain("pub-page-break");
    expect(html).toContain("https://finance.yahoo.com/quote/RELIANCE.NS");
    expect(html).toContain("https://economictimes.indiatimes.com/reliance");
    expect(html).toContain("Economic Times");
    expect(html).toContain("Secondary");
    expect(html).toContain("FY2025");
    expect(html).toContain("FY2026");
    expect(html).toContain("₹4,500 Cr");
    expect(html).toContain("0.92x");
    expect(html).not.toContain("92.0%");
    expect(html).toContain("<svg");
    expect(html).toContain("[CALC · c_vol]");
    expect(html).toContain("c_rev");
    expect(html).toContain("No investment advice, valuation forecast, or conviction rating is issued.");
  });

  it("handles unavailable technical/fundamental data honestly without fabricating numbers", () => {
    const html = renderToStaticMarkup(
      <ResearchReportView
        detail={{ ...baseDetail, ticker: "KOTAKBANK", company_name: "Kotak Mahindra Bank", market: "BSE", status: "partial" }}
        reportMarkdown="# Research Report: KOTAKBANK"
        claims={[]}
        contradictions={[{ agent_a: "fundamental", agent_b: "news", severity: "medium", description: "Strong earnings vs cautious headline tone" }]}
        fundamental={null}
        technical={{ agent: "technical", status: "unavailable", attempts: 1, error: "Rows with null OHLC dropped; 11 usable rows; at least 15 required", data: {} as TechnicalData, limitations: ["Rows with null OHLC dropped; 11 usable rows; at least 15 required"] }}
        news={null}
        risk={null}
      />
    );

    expect(html).toContain("Technical Analysis Unavailable");
    expect(html).toContain("11 usable rows; at least 15 required");
    expect(html).toContain("Strong earnings vs cautious headline tone");
    expect(html).not.toContain("<svg");
  });
});
