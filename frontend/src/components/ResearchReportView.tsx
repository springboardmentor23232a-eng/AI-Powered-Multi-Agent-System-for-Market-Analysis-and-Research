import { useMemo } from "react";
import type {
  AgentOutput,
  Claim,
  Contradiction,
  FundamentalData,
  NewsData,
  RiskData,
  TaskDetail,
  TechnicalData,
} from "../api/types";
import { currency, pct, shortDate } from "../lib/format";
import MlDisclaimerBanner from "./MlDisclaimerBanner";

export interface ResearchReportViewProps {
  detail: TaskDetail;
  reportMarkdown: string;
  claims: Claim[];
  contradictions: Contradiction[];
  fundamental: AgentOutput<FundamentalData> | null;
  technical: AgentOutput<TechnicalData> | null;
  news: AgentOutput<NewsData> | null;
  risk: AgentOutput<RiskData> | null;
}

interface ParsedSourceRow {
  sourceType: string;
  title: string;
  url: string | null;
  asOf: string;
  retrieved: string;
  hash: string;
}

function parseSourcesFromMarkdown(md: string): ParsedSourceRow[] {
  const lines = md.split("\n");
  const idx = lines.findIndex((l) => l.trim().startsWith("## Sources"));
  if (idx === -1) return [];
  const rows: ParsedSourceRow[] = [];
  for (let i = idx + 1; i < lines.length; i++) {
    const line = lines[i].trim();
    if (line.startsWith("## ") || line === "---") break;
    if (!line.startsWith("|") || line.startsWith("| Type |") || line.startsWith("|---")) continue;
    const cols = line
      .split("|")
      .slice(1, -1)
      .map((c) => c.trim());
    if (cols.length < 5) continue;
    const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(cols[1]);
    rows.push({
      sourceType: cols[0],
      title: linkMatch ? linkMatch[1] : cols[1],
      url: linkMatch ? linkMatch[2] : null,
      asOf: cols[2],
      retrieved: cols[3],
      hash: cols[4].replace(/`/g, ""),
    });
  }
  return rows;
}

function parseMarkdownBulletMap(md: string, heading: string): Record<string, { value: string; ref?: string }> {
  const lines = md.split("\n");
  const idx = lines.findIndex((l) => l.trim() === `## ${heading}`);
  if (idx === -1) return {};
  const map: Record<string, { value: string; ref?: string }> = {};
  for (let i = idx + 1; i < lines.length; i++) {
    const line = lines[i].trim();
    if (line.startsWith("## ")) break;
    if (!line.startsWith("- ")) continue;
    const body = line.slice(2);
    const refMatch = /\s*`\[(FACT|CALC|AI) · ([^\]]+)\]`$/.exec(body);
    const clean = refMatch ? body.slice(0, refMatch.index).trim() : body;
    const colon = clean.indexOf(":");
    if (colon > 0) {
      const key = clean.slice(0, colon).trim();
      const val = clean.slice(colon + 1).replace(/\*\*/g, "").trim();
      map[key] = { value: val, ref: refMatch ? `${refMatch[1]} · ${refMatch[2]}` : undefined };
    }
  }
  return map;
}

function parseAsOfFromMarkdown(md: string): { asOfSession: string | null; retrievedAt: string | null } {
  const sessionMatch = /Price data as of last completed session \(([^)]+)\)/.exec(md);
  const retrievedMatch = /Price data retrieved at ([^.]+)\./.exec(md);
  return {
    asOfSession: sessionMatch ? sessionMatch[1] : null,
    retrievedAt: retrievedMatch ? retrievedMatch[1] : null,
  };
}

function claimTagShort(type: Claim["type"]): "FACT" | "CALC" | "AI" {
  if (type === "CALCULATED") return "CALC";
  if (type === "INTERPRETATION") return "AI";
  return "FACT";
}

function SignalBadgeText({ signal }: { signal: string | null | undefined }) {
  if (!signal) return <span className="pub-badge pub-badge-neutral">Unavailable</span>;
  const s = signal.toLowerCase();
  const cls =
    s === "bullish" || s === "positive"
      ? "pub-badge pub-badge-pos"
      : s === "bearish" || s === "negative"
        ? "pub-badge pub-badge-neg"
        : "pub-badge pub-badge-neutral";
  return <span className={cls}>{signal.charAt(0).toUpperCase() + signal.slice(1)}</span>;
}

function ClaimRef({ claim }: { claim?: Claim }) {
  if (!claim) return null;
  return (
    <span className="pub-claim-ref" title={`Claim ${claim.claim_id} (${claim.type})`}>
      [{claimTagShort(claim.type)} · {claim.claim_id}]
    </span>
  );
}

function StaticTechnicalSvg({ technical }: { technical: TechnicalData }) {
  const chart = technical.chart;
  if (!chart?.close?.length || !chart?.dates?.length) return null;

  const n = Math.min(chart.close.length, 180);
  const start = chart.close.length - n;
  const closes = chart.close.slice(start);
  const dates = chart.dates.slice(start);
  const sma50 = (chart.sma50 || []).slice(start);
  const sma200 = (chart.sma200 || []).slice(start);

  const allVals = [
    ...closes,
    ...sma50.filter((v): v is number => typeof v === "number"),
    ...sma200.filter((v): v is number => typeof v === "number"),
  ];
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const span = maxVal - minVal || 1;

  const W = 720;
  const H = 210;
  const pad = { t: 16, r: 58, b: 28, l: 12 };
  const cw = W - pad.l - pad.r;
  const ch = H - pad.t - pad.b;

  const toPoints = (arr: (number | null)[]) => {
    const pts: string[] = [];
    arr.forEach((v, i) => {
      if (typeof v !== "number") return;
      const x = pad.l + (i / Math.max(n - 1, 1)) * cw;
      const y = pad.t + ch - ((v - minVal) / span) * ch;
      pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    });
    return pts.join(" ");
  };

  const closePts = toPoints(closes);
  const sma50Pts = toPoints(sma50);
  const sma200Pts = toPoints(sma200);

  return (
    <figure className="pub-chart-box">
      <div className="pub-chart-header">
        <div>
          <span className="pub-chart-title">Historical Closing Price &amp; Moving Averages</span>
          <span className="pub-chart-sub">Last {n} trading sessions ({dates[0]} to {dates[dates.length - 1]})</span>
        </div>
        <div className="pub-chart-legend">
          <span><i style={{ background: "#20242C" }} /> Close</span>
          {sma50Pts && <span><i style={{ background: "#1D4ED8" }} /> SMA 50</span>}
          {sma200Pts && <span><i style={{ background: "#7C2D36" }} /> SMA 200</span>}
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label="Historical price and moving averages">
        {[0, 0.25, 0.5, 0.75, 1].map((p, idx) => {
          const y = pad.t + ch * (1 - p);
          const price = minVal + span * p;
          return (
            <g key={idx}>
              <line x1={pad.l} y1={y} x2={W - pad.r} y2={y} stroke="#E3E6EB" strokeWidth="1" strokeDasharray="3 3" />
              <text x={W - pad.r + 6} y={y + 3} fill="#626B78" fontSize="9.5" fontFamily="Inter, sans-serif">
                {price.toLocaleString("en-IN", { maximumFractionDigits: 0 })}
              </text>
            </g>
          );
        })}
        {sma200Pts && <polyline points={sma200Pts} fill="none" stroke="#7C2D36" strokeWidth="1.3" strokeDasharray="4 2" />}
        {sma50Pts && <polyline points={sma50Pts} fill="none" stroke="#1D4ED8" strokeWidth="1.4" />}
        {closePts && <polyline points={closePts} fill="none" stroke="#20242C" strokeWidth="1.8" />}
        <text x={pad.l} y={H - 8} fill="#626B78" fontSize="9">{dates[0]}</text>
        <text x={pad.l + cw / 2} y={H - 8} textAnchor="middle" fill="#626B78" fontSize="9">{dates[Math.floor(dates.length / 2)]}</text>
        <text x={W - pad.r} y={H - 8} textAnchor="end" fill="#626B78" fontSize="9">{dates[dates.length - 1]}</text>
      </svg>
    </figure>
  );
}

export function ResearchReportView({
  detail,
  reportMarkdown,
  claims,
  contradictions,
  fundamental,
  technical,
  news,
  risk,
}: ResearchReportViewProps) {
  const verifiedClaims = useMemo(() => claims.filter((c) => c.verified), [claims]);
  const blockedCount = claims.length - verifiedClaims.length;
  const verifiedPct = claims.length ? ((verifiedClaims.length / claims.length) * 100).toFixed(1) : "0.0";

  const sources = useMemo(() => parseSourcesFromMarkdown(reportMarkdown), [reportMarkdown]);
  const overviewMap = useMemo(() => parseMarkdownBulletMap(reportMarkdown, "Company Overview"), [reportMarkdown]);
  const { asOfSession, retrievedAt } = useMemo(() => parseAsOfFromMarkdown(reportMarkdown), [reportMarkdown]);

  const companyName =
    detail.company_name ||
    overviewMap["Company name"]?.value ||
    detail.ticker;

  const claimsByAgent = useMemo(() => {
    const grouped: Record<string, Claim[]> = { fundamental: [], technical: [], news: [], risk: [] };
    for (const c of verifiedClaims) {
      if (!grouped[c.agent]) grouped[c.agent] = [];
      grouped[c.agent].push(c);
    }
    return grouped;
  }, [verifiedClaims]);

  const allLimitations = useMemo(() => {
    const items: { category: string; text: string }[] = [];
    const agents: [string, AgentOutput<unknown> | null][] = [
      ["Fundamental", fundamental],
      ["Technical", technical],
      ["News", news],
      ["Risk", risk],
    ];
    for (const [label, ag] of agents) {
      if (!ag) {
        items.push({ category: "Source & Agent Availability", text: `${label}: section not run.` });
        continue;
      }
      if (ag.status !== "success") {
        items.push({
          category: "Source & Agent Availability",
          text: `${label}: unavailable${ag.error ? ` (${ag.error})` : ""}.`,
        });
      }
      for (const lim of ag.limitations || []) {
        const lower = lim.toLowerCase();
        const category = lower.includes("peer")
          ? "Peer Coverage"
          : lower.includes("period") || lower.includes("year") || lower.includes("session") || lower.includes("history")
            ? "Historical & Period Coverage"
            : lower.includes("stale") || lower.includes("missing") || lower.includes("null")
              ? "Data Completeness"
              : lower.includes("ai") || lower.includes("sentiment") || lower.includes("classification")
                ? "AI & Classification Methodology"
                : `${label} Methodology`;
        items.push({ category, text: `[${label}] ${lim}` });
      }
    }
    if (blockedCount > 0) {
      items.push({
        category: "Claim Verification",
        text: `${blockedCount} claim(s) failed automated verification and were excluded from the report body.`,
      });
    }
    return items;
  }, [fundamental, technical, news, risk, blockedCount]);

  const fData = fundamental?.status === "success" ? fundamental.data : null;
  const tData = technical?.status === "success" ? technical.data : null;
  const nData = news?.status === "success" ? news.data : null;
  const rData = risk?.status === "success" ? risk.data : null;

  const drawdownClaim = claimsByAgent.risk.find((c) => c.text.toLowerCase().includes("drawdown"));
  const volClaim = claimsByAgent.risk.find((c) => c.text.toLowerCase().includes("volatility"));

  const metricFmt = (v: number | null | undefined, isPct = false) => {
    if (v === null || v === undefined || Number.isNaN(v)) return "Unavailable";
    return isPct ? pct(v) : v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  };

  const compactCurrency = (v: number | null | undefined) => {
    if (v === null || v === undefined || Number.isNaN(v)) return "Unavailable";
    if (detail.market === "NASDAQ" || detail.market === "NYSE") {
      if (Math.abs(v) >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
      if (Math.abs(v) >= 1e6) return `$${(v / 1e6).toFixed(2)}M`;
      return currency(v, detail.market);
    }
    if (Math.abs(v) >= 1e7) {
      return `₹${(v / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 0 })} Cr`;
    }
    return currency(v, detail.market);
  };

  const drawdownDetail = claimsByAgent.risk.find((c) => c.text.toLowerCase().includes("peak, trough"))?.evidence?.result as
    | { peak_date?: string; trough_date?: string; recovery_status?: string }
    | undefined;
  const fundamentalHighlights = claimsByAgent.fundamental.filter(
    (c) => c.type === "INTERPRETATION" && !c.text.startsWith("Fundamental findings.")
  );
  const lastCloseVal =
    tData?.indicators.last_close ??
    tData?.indicators.close ??
    (tData?.chart?.close?.length ? tData.chart.close[tData.chart.close.length - 1] : null);
  const periodReturnVal = tData?.indicators.return_1y ?? tData?.indicators.total_return ?? null;

  return (
    <article className="pub-report print-report" data-testid="institutional-report">
      {/* COVER / EDITORIAL HEADER */}
      <header className="pub-header">
        <div className="pub-eyebrow-row">
          <span className="pub-brand">VERITAS INTELLIGENCE · EQUITY RESEARCH PUBLICATION</span>
          <span className="pub-verified-pill">
            System-Validated Evidence: {verifiedClaims.length}/{claims.length} ({verifiedPct}%)
          </span>
        </div>

        <h1 className="pub-main-title">
          {companyName} ({detail.ticker})
        </h1>
        <p className="pub-subtitle">
          Evidence-Audited Equity Intelligence Dossier · {detail.market || "NSE"} Exchange
        </p>

        <dl className="pub-meta-grid">
          <div>
            <dt>Exchange</dt>
            <dd>{detail.market || "NSE"}</dd>
          </div>
          <div>
            <dt>Research Horizon</dt>
            <dd>{detail.requested_period || detail.period || "1Y"}</dd>
          </div>
          <div>
            <dt>Report Date</dt>
            <dd>{shortDate(detail.created_at)}</dd>
          </div>
          <div>
            <dt>Price Data As Of</dt>
            <dd>{asOfSession || detail.as_of || "Latest session"}</dd>
          </div>
          <div>
            <dt>Report ID</dt>
            <dd className="pub-mono">{detail.task_id.slice(0, 12)}</dd>
          </div>
          <div>
            <dt>Verification Status</dt>
            <dd>{verifiedClaims.length} Verified / {blockedCount} Excluded</dd>
          </div>
        </dl>
        {retrievedAt && (
          <p className="pub-retrieved-note">
            Market data retrieved at {retrievedAt}. Claim classifications distinguish sourced facts (FACT), reproducible calculations (CALC), and model interpretations (AI).
          </p>
        )}
      </header>

      {/* 1. EXECUTIVE SUMMARY */}
      <section className="pub-section">
        <h2 className="pub-h2">1. Executive Summary</h2>
        <div className="pub-summary-grid">
          <div className="pub-summary-cell">
            <div className="pub-summary-label">Fundamental Assessment</div>
            <div className="pub-summary-val"><SignalBadgeText signal={fData?.signal} /></div>
            <p className="pub-summary-note">{fData ? fData.summary : "Fundamental analysis unavailable for this run."}</p>
          </div>
          <div className="pub-summary-cell">
            <div className="pub-summary-label">Technical Assessment</div>
            <div className="pub-summary-val"><SignalBadgeText signal={tData?.signal} /></div>
            <p className="pub-summary-note">{tData ? tData.summary : "Technical analysis unavailable due to insufficient price history."}</p>
          </div>
          <div className="pub-summary-cell">
            <div className="pub-summary-label">News &amp; Corporate Events</div>
            <div className="pub-summary-val"><SignalBadgeText signal={nData?.signal} /></div>
            <p className="pub-summary-note">{nData ? `${nData.items?.length ?? 0} recent article(s) analysed. ${nData.summary}` : "News feed unavailable."}</p>
          </div>
          <div className="pub-summary-cell">
            <div className="pub-summary-label">Risk &amp; Disagreements</div>
            <div className="pub-summary-val">
              <span className="pub-badge pub-badge-neutral">
                {contradictions.length} Contradiction{contradictions.length === 1 ? "" : "s"}
              </span>
            </div>
            <p className="pub-summary-note">
              {rData
                ? `Annualized volatility ${metricFmt(rData.volatility_annualized, true)}; max drawdown ${metricFmt(rData.max_drawdown, true)}.`
                : "Risk metrics unavailable."}
            </p>
          </div>
        </div>

        <p className="pub-body">
          This publication synthesizes automated fundamental, technical, corporate-event, and risk analysis for{" "}
          <strong>{companyName}</strong> ({detail.ticker} · {detail.market || "NSE"}). Across all executed agents,{" "}
          <strong>{verifiedClaims.length} of {claims.length}</strong> claims ({verifiedPct}%) passed automated verification, and{" "}
          <strong>{contradictions.length}</strong> inter-agent disagreement{contradictions.length === 1 ? " was" : "s were"} detected.
          No investment advice, valuation forecast, or conviction rating is issued.
        </p>

        {allLimitations.length > 0 && (
          <div className="pub-callout">
            <div className="pub-callout-title">Key Data Limitations ({allLimitations.length})</div>
            <ul className="pub-compact-list">
              {allLimitations.slice(0, 4).map((l, idx) => (
                <li key={idx}>{l.text}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* 2. COMPANY OVERVIEW */}
      <section className="pub-section">
        <h2 className="pub-h2">2. Company Overview</h2>
        <table className="pub-table">
          <thead>
            <tr>
              <th>Attribute</th>
              <th>Verified Disclosure</th>
              <th className="pub-right">Reference</th>
            </tr>
          </thead>
          <tbody>
            {["Company name", "Sector", "Industry", "Market capitalisation", "Currency"].map((field) => {
              const entry = overviewMap[field];
              return (
                <tr key={field}>
                  <td className="pub-td-label">{field}</td>
                  <td>{entry ? entry.value : "Unavailable"}</td>
                  <td className="pub-right pub-mono-sm">{entry?.ref ? `[${entry.ref}]` : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      {/* 3. FUNDAMENTAL ANALYSIS */}
      <section className="pub-section">
        <h2 className="pub-h2">3. Fundamental Analysis</h2>
        {!fData ? (
          <div className="pub-callout">
            Fundamental analysis unavailable{fundamental?.error ? `: ${fundamental.error}` : "."}
          </div>
        ) : (
          <>
            <div className="pub-two-col">
              <div>
                <h3 className="pub-h3">Growth &amp; Profitability</h3>
                <table className="pub-table">
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th className="pub-right">Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr><td className="pub-td-label">Revenue Growth</td><td className="pub-right">{metricFmt(fData.metrics.revenue_growth, true)}</td></tr>
                    <tr><td className="pub-td-label">Net Income Growth</td><td className="pub-right">{metricFmt(fData.metrics.net_income_growth, true)}</td></tr>
                    <tr><td className="pub-td-label">Gross Margin</td><td className="pub-right">{metricFmt(fData.metrics.gross_margin, true)}</td></tr>
                    <tr><td className="pub-td-label">Operating Margin</td><td className="pub-right">{metricFmt(fData.metrics.operating_margin, true)}</td></tr>
                    <tr><td className="pub-td-label">Net Margin</td><td className="pub-right">{metricFmt(fData.metrics.net_margin, true)}</td></tr>
                    <tr><td className="pub-td-label">Return on Equity (ROE)</td><td className="pub-right">{metricFmt(fData.metrics.roe, true)}</td></tr>
                  </tbody>
                </table>
              </div>

              <div>
                <h3 className="pub-h3">Cash Flow, Leverage &amp; Valuation</h3>
                <table className="pub-table">
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th className="pub-right">Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr><td className="pub-td-label">Free Cash Flow</td><td className="pub-right">{compactCurrency(fData.metrics.free_cash_flow)}</td></tr>
                    <tr><td className="pub-td-label">Cash Conversion</td><td className="pub-right">{fData.metrics.cash_conversion != null ? `${metricFmt(fData.metrics.cash_conversion)}x` : "Unavailable"}</td></tr>
                    <tr><td className="pub-td-label">Debt to Equity</td><td className="pub-right">{metricFmt(fData.metrics.debt_to_equity)}</td></tr>
                    <tr><td className="pub-td-label">Current Ratio</td><td className="pub-right">{metricFmt(fData.metrics.current_ratio)}</td></tr>
                    <tr><td className="pub-td-label">P/E Ratio</td><td className="pub-right">{metricFmt(fData.metrics.pe)}</td></tr>
                    <tr><td className="pub-td-label">P/B Ratio</td><td className="pub-right">{metricFmt(fData.metrics.pb)}</td></tr>
                  </tbody>
                </table>
              </div>
            </div>

            {fData.historical_rows && fData.historical_rows.length > 0 && (
              <>
                <h3 className="pub-h3">Historical Financial Performance</h3>
                <table className="pub-table">
                  <thead>
                    <tr>
                      <th>Fiscal Year</th>
                      <th className="pub-right">Revenue</th>
                      <th className="pub-right">Revenue YoY</th>
                      <th className="pub-right">Net Income</th>
                      <th className="pub-right">Net Income YoY</th>
                      <th className="pub-right">Net Margin</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fData.historical_rows.map((r) => (
                      <tr key={r.year}>
                        <td className="pub-td-label">FY{r.year}</td>
                        <td className="pub-right pub-nowrap">{compactCurrency(r.revenue)}</td>
                        <td className="pub-right pub-nowrap">{metricFmt(r.revenue_yoy, true)}</td>
                        <td className="pub-right pub-nowrap">{compactCurrency(r.net_income)}</td>
                        <td className="pub-right pub-nowrap">{metricFmt(r.net_income_yoy, true)}</td>
                        <td className="pub-right pub-nowrap">{metricFmt(r.net_margin, true)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}

            {fundamentalHighlights.length > 0 && (
              <>
                <h3 className="pub-h3">Analytical Highlights</h3>
                <ul className="pub-list">
                  {fundamentalHighlights.map((c) => (
                    <li key={c.claim_id}>
                      <span>{c.text}</span> <ClaimRef claim={c} />
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </section>

      {/* 4. TECHNICAL ANALYSIS */}
      <section className="pub-section">
        <h2 className="pub-h2">4. Technical Analysis</h2>
        {!tData ? (
          <div className="pub-callout">
            <div className="pub-callout-title">Technical Analysis Unavailable</div>
            <p className="pub-body">{technical?.error || technical?.limitations?.join("; ") || "Insufficient historical OHLCV rows."}</p>
          </div>
        ) : (
          <>
            <StaticTechnicalSvg technical={tData} />
            <div className="pub-two-col">
              <div>
                <h3 className="pub-h3">Moving Averages &amp; Trend</h3>
                <table className="pub-table">
                  <thead>
                    <tr><th>Indicator</th><th className="pub-right">Value</th></tr>
                  </thead>
                  <tbody>
                    <tr><td className="pub-td-label">Last Close</td><td className="pub-right">{currency(lastCloseVal, detail.market)}</td></tr>
                    <tr><td className="pub-td-label">SMA 20</td><td className="pub-right">{currency(tData.indicators.sma20, detail.market)}</td></tr>
                    <tr><td className="pub-td-label">EMA 20</td><td className="pub-right">{currency(tData.indicators.ema20, detail.market)}</td></tr>
                    <tr><td className="pub-td-label">SMA 50</td><td className="pub-right">{currency(tData.indicators.sma50, detail.market)}</td></tr>
                    <tr><td className="pub-td-label">SMA 200</td><td className="pub-right">{currency(tData.indicators.sma200, detail.market)}</td></tr>
                  </tbody>
                </table>
              </div>
              <div>
                <h3 className="pub-h3">Momentum, Volatility &amp; Levels</h3>
                <table className="pub-table">
                  <thead>
                    <tr><th>Indicator</th><th className="pub-right">Value</th></tr>
                  </thead>
                  <tbody>
                    <tr><td className="pub-td-label">RSI (14)</td><td className="pub-right">{metricFmt(tData.indicators.rsi14)}</td></tr>
                    <tr><td className="pub-td-label">MACD</td><td className="pub-right">{metricFmt(tData.indicators.macd)}</td></tr>
                    <tr><td className="pub-td-label">MACD Signal</td><td className="pub-right">{metricFmt(tData.indicators.macd_signal)}</td></tr>
                    <tr><td className="pub-td-label">1Y Period Return</td><td className="pub-right">{metricFmt(periodReturnVal, true)}</td></tr>
                    <tr><td className="pub-td-label">Volatility (Annualized)</td><td className="pub-right">{metricFmt(tData.indicators.volatility, true)}</td></tr>
                  </tbody>
                </table>
              </div>
            </div>

            {tData.conditions && tData.conditions.length > 0 && (
              <>
                <h3 className="pub-h3">Observed Technical Conditions</h3>
                <ul className="pub-list">
                  {tData.conditions.map((cond, idx) => (
                    <li key={idx}>{cond}</li>
                  ))}
                </ul>
              </>
            )}
            <p className="pub-footnote">
              Technical indicators describe historical price-volume behaviour and are not predictions of future returns.
            </p>
          </>
        )}
      </section>

      {/* 5. NEWS AND CORPORATE EVENTS */}
      <section className="pub-section">
        <h2 className="pub-h2">5. News and Corporate Events</h2>
        <p className="pub-footnote">
          Headline publication dates and source links are sourced facts (FACT); sentiment labels are model-classified interpretations (AI).
        </p>
        {!nData || !nData.items?.length ? (
          <div className="pub-callout">No recent news or corporate event disclosures available for this security.</div>
        ) : (
          <table className="pub-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Category</th>
                <th>Sentiment (AI)</th>
                <th>Headline &amp; Source</th>
              </tr>
            </thead>
            <tbody>
              {nData.items.map((item, idx) => (
                <tr key={idx}>
                  <td className="pub-mono-sm pub-nowrap">{(item.published_at || "").slice(0, 10) || "Undated"}</td>
                  <td className="pub-nowrap">{item.event_type || "general"}</td>
                  <td className="pub-nowrap"><SignalBadgeText signal={item.sentiment} /></td>
                  <td>
                    <a href={item.url} target="_blank" rel="noreferrer" className="pub-link">
                      {item.title}
                    </a>
                    {(item.publisher || item.source_tier) && (
                      <div className="pub-mono-sm">
                        {item.publisher || "Unknown publisher"} · {item.source_tier === "official" ? "Official" : "Secondary"}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* 6. RISK ASSESSMENT */}
      <section className="pub-section">
        <h2 className="pub-h2">6. Risk Assessment</h2>
        {!rData ? (
          <div className="pub-callout">Risk assessment unavailable{risk?.error ? `: ${risk.error}` : "."}</div>
        ) : (
          <>
            <div className="pub-risk-box">
              <div className="pub-risk-metrics">
                <div>
                  <div className="pub-summary-label">Annualized Volatility</div>
                  <div className="pub-risk-num">{metricFmt(rData.volatility_annualized, true)}</div>
                  <ClaimRef claim={volClaim} />
                </div>
                <div>
                  <div className="pub-summary-label">Maximum Drawdown</div>
                  <div className="pub-risk-num">{metricFmt(rData.max_drawdown, true)}</div>
                  <ClaimRef claim={drawdownClaim} />
                </div>
                <div>
                  <div className="pub-summary-label">Inter-Agent Contradictions</div>
                  <div className="pub-risk-num">{contradictions.length}</div>
                </div>
              </div>
              {(drawdownDetail || drawdownClaim) && (
                <p className="pub-body" style={{ marginTop: "0.75rem" }}>
                  <strong>Drawdown Profile:</strong>{" "}
                  {drawdownDetail
                    ? `Peak ${drawdownDetail.peak_date || "—"} to trough ${drawdownDetail.trough_date || "—"}; recovery status: ${drawdownDetail.recovery_status || "—"}.`
                    : drawdownClaim?.text}{" "}
                  <ClaimRef claim={drawdownClaim} />
                </p>
              )}
            </div>

            {rData.risks && rData.risks.length > 0 && (
              <>
                <h3 className="pub-h3">Identified Risk Factors</h3>
                <ul className="pub-list">
                  {rData.risks.map((rk, i) => (
                    <li key={i}>{rk}</li>
                  ))}
                </ul>
              </>
            )}

            {rData.scenarios && rData.scenarios.length > 0 && (
              <>
                <h3 className="pub-h3">Qualitative Risk Scenarios</h3>
                <ul className="pub-list">
                  {rData.scenarios.map((sc, i) => (
                    <li key={i}>{sc}</li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </section>

      {/* 7. CONFLICTING FINDINGS */}
      <section className="pub-section">
        <h2 className="pub-h2">7. Conflicting Findings</h2>
        {contradictions.length === 0 ? (
          <p className="pub-body">
            No inter-agent contradictions were detected across the available evidence for this run. The absence of detected contradictions does not imply the absence of investment, market, or data-quality risk.
          </p>
        ) : (
          <table className="pub-table">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Agents</th>
                <th>Disagreement Description</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {contradictions.map((c, idx) => (
                <tr key={idx}>
                  <td className="pub-nowrap"><SignalBadgeText signal={c.severity} /></td>
                  <td className="pub-nowrap">{c.agent_a} vs {c.agent_b}</td>
                  <td>{c.description}</td>
                  <td className="pub-nowrap">Flagged for Review</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* 8. DATA LIMITATIONS AND UNCERTAINTY */}
      <section className="pub-section">
        <h2 className="pub-h2">8. Data Limitations and Uncertainty</h2>
        {allLimitations.length === 0 ? (
          <p className="pub-body">No material data limitations recorded for this run.</p>
        ) : (
          <table className="pub-table">
            <thead>
              <tr>
                <th>Category</th>
                <th>Recorded Limitation</th>
              </tr>
            </thead>
            <tbody>
              {allLimitations.map((l, idx) => (
                <tr key={idx}>
                  <td className="pub-td-label pub-nowrap">{l.category}</td>
                  <td>{l.text}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* 9. SOURCES AND METHODOLOGY */}
      <section className="pub-section">
        <h2 className="pub-h2">9. Sources and Methodology</h2>
        {sources.length === 0 ? (
          <p className="pub-body">No external source records logged.</p>
        ) : (
          <table className="pub-table">
            <thead>
              <tr>
                <th>Type</th>
                <th>Source &amp; Clickable Reference</th>
                <th>Period / As Of</th>
                <th>Retrieved (IST)</th>
                <th>Hash</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((s, idx) => (
                <tr key={idx}>
                  <td className="pub-nowrap">{s.sourceType}</td>
                  <td>
                    {s.url ? (
                      <a href={s.url} target="_blank" rel="noreferrer" className="pub-link">
                        {s.title}
                      </a>
                    ) : (
                      s.title
                    )}
                  </td>
                  <td className="pub-mono-sm pub-nowrap">{s.asOf}</td>
                  <td className="pub-mono-sm pub-nowrap">{s.retrieved}</td>
                  <td className="pub-mono-sm">{s.hash}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* 10. EVIDENCE APPENDIX & CLAIMS LEDGER */}
      <section className="pub-section pub-page-break">
        <h2 className="pub-h2">10. Evidence Appendix &amp; Claims Ledger</h2>
        <p className="pub-footnote">
          Complete audit trail of verified and excluded claims ({verifiedClaims.length} verified, {blockedCount} excluded).
        </p>
        <table className="pub-table pub-table-compact">
          <thead>
            <tr>
              <th>Claim ID</th>
              <th>Agent</th>
              <th>Class</th>
              <th>Status</th>
              <th>Statement</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((c) => (
              <tr key={c.claim_id}>
                <td className="pub-mono-sm pub-nowrap">{c.claim_id}</td>
                <td className="pub-nowrap">{c.agent}</td>
                <td className="pub-mono-sm pub-nowrap">{claimTagShort(c.type)}</td>
                <td className="pub-nowrap">{c.verified ? "Verified" : "Excluded"}</td>
                <td>{c.text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {/* 11. REGULATORY & ML METHODOLOGY DISCLAIMER */}
      <div className="mb-4">
        <MlDisclaimerBanner compact />
      </div>
      <footer className="pub-disclaimer">
        <div className="pub-disclaimer-head">
          <span>REGULATORY DISCLAIMER</span>
          <span className="pub-mono-sm">Veritas Equity Intelligence · {detail.ticker} · ID {detail.task_id.slice(0, 8)}</span>
        </div>
        <p>
          Veritas Equity Research is an automated financial research platform for informational and analytical assistance only. This document does not constitute investment, financial, legal, or tax advice, nor a solicitation to buy or sell any security. All claims are classified as sourced data (FACT), reproducible computation (CALC), or model interpretation (AI) and are system-validated against recorded sources.
        </p>
      </footer>
    </article>
  );
}
