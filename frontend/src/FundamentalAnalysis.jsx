import { useState } from "react";

const formatter = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const fmt = (value, unit = "") => value == null ? "Unavailable" : formatter.format(value) + unit;
const amount = (value) => fmt(value, "M");
const outcome = { 0: "Zero or negative net income", 1: "Positive net income" };
const formatDateTime = (value) => {
  if (!value) return "Unavailable";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toUTCString();
};
const valuation = [
  ["pe", "Implied P/E", "×"], ["pb", "Implied P/B", "×"],
  ["eps", "EPS", " USD"], ["roa", "Return on assets", "%"], ["gross_margin", "Gross margin", "%"],
];
const comparisons = [
  valuation[0], valuation[1], ["net_margin", "Net profit margin", "%"],
  ["roe", "Return on equity", "%"], ["debt_equity", "Debt / equity", "×"],
];
const historyColumns = [
  ["revenue", "Revenue", "M"], ["revenue_growth_pct", "Revenue YoY", "%"],
  ["net_income", "Net income", "M"], ["net_income_growth_pct", "Net income YoY", "%"],
  ["ebitda", "EBITDA", "M"], ["gross_margin", "Gross margin", "%"],
  ["net_margin", "Net profit margin", "%"], ["roe", "ROE", "%"],
  ["current_ratio", "Current ratio", "×"], ["debt_equity", "Debt / equity", "×"],
  ["equity", "Equity", "M"], ["operating_cash_flow", "Operating cash flow", "M"],
  ["investing_cash_flow", "Investing cash flow", "M"], ["financing_cash_flow", "Financing cash flow", "M"],
];
const trajectory = [
  ["revenue", "Revenue", "#61dbc3"], ["net_income", "Net income", "#a9a2ff"], ["ebitda", "EBITDA", "#ffbf72"],
];
const cashFlows = [
  ["operating_cash_flow", "Operating", "#61dbc3"], ["investing_cash_flow", "Investing", "#ffbf72"],
  ["financing_cash_flow", "Financing", "#a9a2ff"],
];

function Chart({ rows, series, title, currency }) {
  const ordered = [...rows].reverse();
  const values = ordered.flatMap((row) => series.map(([key]) => row[key]).filter((value) => value != null));
  if (!values.length) return <p className="muted">No values available for {title.toLowerCase()}.</p>;
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const width = Math.max(550, ordered.length * 50 + 80);
  const stride = (width - 76) / ordered.length;
  const barWidth = Math.min(18, 0.78 * stride / series.length);
  const y = (value) => 186 - (value - low) / (high - low || 1) * 150;
  return <figure className="dataset-chart">
    <figcaption>{title} <span className="muted">· {currency} millions</span></figcaption>
    <div className="fundamental-table">
      <svg viewBox={`0 0 ${width} 216`} role="img" aria-label={title} style={{ minWidth: width }}>
        {[high, low].filter((value, index, ticks) => ticks.indexOf(value) === index).map((value) =>
          <text key={value} x="4" y={y(value) - 4}>{fmt(value)}</text>)}
        <line x1="66" x2={width - 10} y1={y(0)} y2={y(0)} stroke="currentColor" opacity=".4" />
        {ordered.map((row, index) => {
          const x = 66 + stride * (index + .5);
          return <g key={row.year}>
            {series.map(([key, label, color], position) => row[key] == null ? null :
              <rect key={key} x={x + (position - series.length / 2) * barWidth} y={Math.min(y(row[key]), y(0))}
                width={barWidth - 1} height={Math.max(1, Math.abs(y(row[key]) - y(0)))} fill={color}>
                <title>{`FY${row.year} ${label}: ${amount(row[key])} ${currency}`}</title>
              </rect>)}
            <text x={x} y="206" textAnchor="middle">{row.year}</text>
          </g>;
        })}
      </svg>
    </div>
    <ul className="dataset-legend">{series.map(([key, label, color]) =>
      <li key={key}><span style={{ background: color }} />{label}</li>)}</ul>
  </figure>;
}

function Cards({ items, row }) {
  return <dl className="dataset-cards">{items.map(([key, label, unit]) =>
    <div key={key}><dt>{label}</dt><dd>{fmt(row[key], unit)}</dd></div>)}</dl>;
}

function PeerBenchmark({ company, row, peers, isLive }) {
  const [peerTicker, setPeerTicker] = useState("");
  const peer = peers.find((item) => item.ticker === peerTicker) ?? peers[0];
  return <section className="dataset-section">
    <h3>Peer benchmarking</h3>
    {!peer ? <p className="muted">
      {isLive
        ? `Peer comparison is unavailable for live single-ticker Yahoo Finance statements (FY${row.year}), as comparable peer filings are not fetched in this view.`
        : `No comparable peer data is available in ${company.category || "this category"} for FY${row.year}.`}
    </p> : <>
      <label>Compare with <select value={peer.ticker} onChange={(event) => setPeerTicker(event.target.value)}>
        {peers.map((item) => <option key={item.ticker} value={item.ticker}>{item.company_name}</option>)}
      </select></label>
      <p className="muted">Same dataset category ({company.category}) and fiscal year (FY{row.year}). Changes below are relative to the selected peer for valuation and in percentage points for margins and ROE.</p>
      {comparisons.map(([key, label, unit]) => {
        const a = row[key];
        const b = peer[key];
        const max = Math.max(Math.abs(a ?? 0), Math.abs(b ?? 0), 1e-9);
        const difference = a == null || b == null ? null : a - b;
        const relative = difference != null && b > 0 ? 100 * difference / b : null;
        const delta = ["pe", "pb"].includes(key) ? fmt(relative, "%") : fmt(difference, unit === "%" ? " pp" : unit);
        return <div className="dataset-peer" key={key}>
          <strong>{label}</strong>
          {[[company.ticker, a, "#61dbc3"], [peer.ticker, b, "#a9a2ff"]].map(([ticker, value, color]) =>
            <div className="dataset-peer-row" key={ticker}>
              <span>{ticker}</span><span className="dataset-track" aria-hidden="true">
                <span style={{ width: `${50 * Math.abs(value ?? 0) / max}%`,
                  ...(value < 0 ? { right: "50%" } : { left: "50%" }), background: color }} /></span>
              <span>{fmt(value, unit)}</span>
            </div>)}
          {difference !== null && <small className="muted">Difference versus {peer.ticker}: {delta}</small>}
        </div>;
      })}
    </>}
  </section>;
}

function Diagnostics({ prediction }) {
  return <section className="dataset-section">
    <h3>Profitability forecast ({prediction.model || "Random Forest"})</h3>
    <p>Forecast period: <strong>FY{prediction.input_year} → FY{prediction.target_year}</strong> <span className="muted">· Independent of historical statement selection</span></p>
    <strong>{outcome[prediction.class_id] ?? "Prediction unavailable"}</strong>
    {prediction.source && <p className="muted">
      <a href={prediction.source.url} target="_blank" rel="noreferrer">{prediction.source.name}</a>
      {prediction.source.period && ` · Annual period ended ${prediction.source.period}`}
      {prediction.source.retrieved_at && ` · Retrieved ${formatDateTime(prediction.source.retrieved_at)}`}
    </p>}
    {prediction.reason && <p>{prediction.reason}</p>}
    {prediction.actual_class != null && <p>Recorded FY{prediction.target_year} outcome: {outcome[prediction.actual_class]}.</p>}
    {prediction.votes?.length > 0 && <div className="dataset-score">
      {prediction.votes.map(({ class_id, score }) => <div key={class_id}><span>{outcome[class_id]}</span>
        <meter min="0" max="1" value={score}>{fmt(score * 100, "%")}</meter><strong>{fmt(score * 100, "%")}</strong></div>)}
      <small className="muted">Class scores are uncalibrated. Historical test accuracy was 94.29% across 35 company-years, with 2 of 4 non-profitable years detected.</small>
    </div>}
    <details>
      <summary>Model inputs ({(prediction.missing_inputs ?? []).length} missing)</summary>
      <dl className="dataset-cards">{Object.entries(prediction.inputs ?? {}).map(([key, value]) =>
        <div key={key}><dt>{key}</dt><dd>{value == null ? "Missing · training median used if scored" : fmt(value)}</dd></div>)}</dl>
    </details>
    {prediction.tree_checks?.length > 0 && <details>
      <summary>Example decision path</summary>
      <p className="muted">First splits from one tree in the forest. Thresholds are in the dataset's units.</p>
      <ol>{prediction.tree_checks.map((check, index) => <li key={index}>
        {check.feature} {check.operator} {fmt(check.threshold)}
      </li>)}</ol>
    </details>}
    {prediction.importance?.length > 0 && <details>
      <summary>Top features across the trained forest</summary>
      <ul>{prediction.importance.map(({ feature, weight }) => <li key={feature}>{feature} · {fmt(weight * 100, "%")}</li>)}</ul>
      <p className="muted">Global feature importance describes the forest across its training data.</p>
    </details>}
  </section>;
}

function News({ news, year }) {
  const counts = Object.fromEntries(["Positive", "Negative", "Neutral"].map((label) =>
    [label, news.items.filter((item) => item.sentiment === label).length]));
  return <section className="dataset-section">
    <h3>Headline sentiment</h3>
    {news.items.length > 0 ? <>
      <p className="muted">Local news.csv · Keyword-based sentiment · Headlines through calendar {year}</p>
      <p>{Object.entries(counts).map(([label, count]) => `${label}: ${count}`).join(" · ")}</p>
      {counts.Positive > 0 && counts.Negative > 0 && <p>Headlines contain both positive and negative signals.</p>}
      <ul>{news.items.map((item, index) => <li key={index}>
        <strong>{item.sentiment}</strong> · {item.headline} <span className="muted">({item.date})</span>
      </li>)}</ul>
    </> : <p className="muted">{news.status === "invalid" ? "news.csv needs ticker, date and headline columns."
      : news.status === "missing" ? "The financial dataset has no news headlines. Add a local news.csv to enable this section."
      : "No headlines in the local news dataset for this company through the selected year."}</p>}
  </section>;
}

export function FundamentalAnalysis({ data, showFindings = true }) {
  const [trend, setTrend] = useState("all");
  const [row] = data.history;
  const { company, history, peers = [], prediction, news, fundamental } = data;
  const currency = company.currency || "reporting currency";
  const live = Boolean(company.source_url);
  return <div className="dataset-dashboard">
    <header className="dataset-hero">
      <p className="muted">
        {company.ticker} · {company.category} · Fiscal year {row.year}
        {row.period ? ` (ended ${row.period})` : ""} · Currency: {currency}
      </p>
      <h2>{company.company_name}</h2>
      <Cards row={row} items={[
        ["market_cap", "Market cap", `B ${currency}`], ["employees", "Employees", ""],
        ["revenue", "Revenue", `M ${currency}`], ["net_income", "Net income", `M ${currency}`],
      ]} />
    </header>
    <aside className="dataset-audit">
      <strong>Source, currency &amp; units</strong>
      {live ? <p>
        Data source: <a href={company.source_url} target="_blank" rel="noreferrer">{company.data_source || "Yahoo Finance"}</a>
        {company.retrieved_at ? ` · Retrieved ${formatDateTime(company.retrieved_at)}` : ""}.
        {" "}Fiscal year: FY{row.year}{row.period ? ` (${row.period})` : ""}. Currency: {currency}. Units: {currency} millions (EPS in {currency}/share, margins/ROE in %, ratios in ×).
      </p>
        : <p>
          Data source: {company.data_source || "Financial Statements.csv"}. Fiscal year: FY{row.year}. Currency: {currency}.
          {" "}Units: {currency} millions for statement totals, {currency} billions for market cap, {currency}/share for EPS, % for margins/returns/growth, × for ratios.
        </p>}
    </aside>
    {showFindings && fundamental && (fundamental.findings?.length > 0 || fundamental.limitations?.length > 0) && (
      <section className="dataset-section">
        <h3>Fundamental findings &amp; data quality</h3>
        {fundamental.findings?.length > 0 && <ul>{fundamental.findings.map((item, idx) => <li key={idx}>{item}</li>)}</ul>}
        {fundamental.limitations?.length > 0 && <>
          <h4>Missing fields, inconsistencies &amp; coverage notes</h4>
          <ul>{fundamental.limitations.map((item, idx) => <li key={idx}>{item}</li>)}</ul>
        </>}
      </section>
    )}
    <div className="dataset-split">
      <section className="dataset-section">
        <h3>Revenue &amp; earnings trajectory</h3>
        <label>Series <select value={trend} onChange={(event) => setTrend(event.target.value)}>
          <option value="all">All series</option>{trajectory.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <Chart rows={history} series={trend === "all" ? trajectory : trajectory.filter(([key]) => key === trend)} title="Annual performance" currency={currency} />
      </section>
      <section className="dataset-section">
        <h3>Financial assessment</h3>
        <Cards row={row} items={[
          ["revenue_growth_pct", "Revenue growth YoY", "%"], ["net_income_growth_pct", "Net income growth YoY", "%"],
          ["net_margin", "Net profit margin", "%"], ["roe", "Return on equity", "%"],
          ["current_ratio", "Current ratio", "×"], ["debt_equity", "Debt / equity", "×"],
        ]} />
        {row.current_ratio != null && <p>{row.current_ratio >= 1
          ? "Reported current assets cover current liabilities." : "Reported current assets are below current liabilities."}</p>}
        {row.net_income != null && <p>{row.net_income > 0 ? "The company reported a profit for this fiscal year." : "The company reported zero or negative net income for this fiscal year."}</p>}
      </section>
    </div>
    <section className="dataset-section">
      <h3>Profitability margins</h3>
      <Cards row={row} items={[["gross_margin", "Gross margin", "%"], ["net_margin", "Net margin", "%"], ["roa", "Return on assets", "%"]]} />
    </section>
    <section className="dataset-section">
      <h3>Valuation &amp; efficiency</h3>
      <Cards row={row} items={valuation.map(([key, label, unit]) => [key, label, key === "eps" ? ` ${currency}` : unit])} />
      {live && data.valuation_snapshot && <>
        <h4>Yahoo Finance live valuation snapshot</h4>
        <Cards row={data.valuation_snapshot} items={[["pe", "Trailing P/E", "×"], ["pb", "P/B", "×"]]} />
        <p className="muted">Snapshot date: {formatDateTime(data.valuation_snapshot.retrieved_at)}. Live market multiples reflect retrieval-date share price and may differ from fiscal-year-end figures.</p>
      </>}
      {!live && <p className="muted">Implied P/E and P/B use the CSV market cap divided by annual net income and year-end equity respectively. The dataset provides no market cap observation date.</p>}
    </section>
    <PeerBenchmark company={company} row={row} peers={peers} isLive={live} />
    <section className="dataset-section">
      <h3>Historical financial statements</h3>
      <p className="muted">Financial amounts in {currency} millions. YoY growth uses consecutive fiscal years with a positive prior-year base.</p>
      <div className="fundamental-table"><table>
        <thead><tr><th>Fiscal year</th>{historyColumns.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead>
        <tbody>{history.map((entry) => <tr key={entry.year}>
          <th scope="row">FY{entry.year}</th>{historyColumns.map(([key, , unit]) => <td key={key}>{fmt(entry[key], unit)}</td>)}
        </tr>)}</tbody>
      </table></div>
      <h4>Year-over-year revenue</h4>
      <dl className="dataset-cards">{history.filter((entry) => entry.revenue_growth_pct != null).slice(0, 4).map((entry) =>
        <div key={entry.year}><dt>FY{entry.year - 1} → FY{entry.year}</dt><dd>{fmt(entry.revenue_growth_pct, "%")}</dd></div>)}</dl>
      <Chart rows={history} series={cashFlows} title="Operating, investing & financing cash flows" currency={currency} />
    </section>
    {prediction && <Diagnostics prediction={prediction} />}
    {news && <News news={news} year={data.year} />}
  </div>;
}
