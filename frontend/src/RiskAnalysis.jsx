import { useEffect, useRef, useState } from "react";
import { api } from "./api";

const percent = (value) => value == null ? "Unavailable" : `${value.toFixed(2)}%`;
const financialLabels = {
  net_income: "Net income", current_ratio: "Current ratio", equity: "Book equity",
  operating_cash_flow: "Operating cash flow", net_income_growth_pct: "Net income growth",
};

function RiskChart({ title, value, rows = [], field, color, explanation }) {
  const canvas = useRef(null);
  const series = rows.filter((row) => Number.isFinite(row[field]));
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const ctx = element.getContext("2d");
    if (!ctx) return;
    const { width, height } = element;
    ctx.clearRect(0, 0, width, height);
    const values = series.map((row) => row[field]);
    const lo = Math.min(0, ...values);
    const hi = Math.max(0, ...values);
    const y = (number) => height - 14 - (number - lo) / (hi - lo || 1) * (height - 28);
    ctx.strokeStyle = "#355063";
    ctx.lineWidth = 1;
    [lo, (lo + hi) / 2, hi].forEach((tick) => {
      ctx.beginPath(); ctx.moveTo(0, y(tick)); ctx.lineTo(width, y(tick)); ctx.stroke();
    });
    ctx.beginPath();
    series.forEach((row, index) => {
      const x = 4 + index * (width - 8) / (series.length - 1);
      if (index === 0) ctx.moveTo(x, y(row[field]));
      else ctx.lineTo(x, y(row[field]));
    });
    ctx.lineWidth = 3;
    ctx.strokeStyle = color;
    ctx.stroke();
  }, [series, color]);

  return <section className="analysis-panel">
    <h3>{title}</h3><strong className="analysis-value">{percent(value)}</strong>
    {series.length > 1 ? <>
      <canvas ref={canvas} className="analysis-chart" width="760" height="188" role="img"
        aria-label={`${title}: ${percent(series[0][field])} at the start and ${percent(series.at(-1)[field])} at the end`} />
      <div className="analysis-chart-range"><time>{series[0].date}</time><time>{series.at(-1).date}</time></div>
    </> : <p className="muted">Historical series unavailable for this assessment.</p>}
    <p className="muted">{explanation}</p>
  </section>;
}

function Evidence({ items = [], empty = "", }) {
  return items.length ? <ul className="analysis-evidence">{items.map((item) => <li key={item}>{item}</li>)}</ul> : empty ? <p className="muted">{empty}</p> : null;
}

export function ResearchRisk({ data }) {
  const quality = data.data_quality ?? {};
  const checks = data.financial_checks ?? [];
  const financialValue = (row) => {
    if (row.value == null) return "Unavailable";
    if (row.metric === "net_income_growth_pct") return percent(row.value);
    if (row.metric === "current_ratio") return `${row.value.toFixed(2)}×`;
    return `${row.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}M ${data.financial_currency ?? ""}`;
  };

  return <div className="analysis-dashboard">
    <div className="analysis-grid">
      <RiskChart title="Historical volatility" value={data.metrics.volatility_pct} rows={data.history}
        color="#75dbc5" field="volatility_pct" explanation="Annualized volatility from the rolling 20-session daily returns." />
      <RiskChart title="Maximum drawdown" value={data.metrics.max_drawdown_pct} rows={data.history}
        color="#eca9b8" field="drawdown_pct" explanation="Largest decline from a running closing-price peak in the observed window." />
    </div>
    <section className="analysis-panel">
      <h3>Financial and sector-related risks</h3>
      <p>{data.sector ? `${data.sector} · ` : ""}{data.sector_risk}</p>
      {checks.length > 0 && <dl className="analysis-metrics">{checks.map((row) => <div key={row.metric}>
        <dt>{financialLabels[row.metric] ?? row.metric}</dt><dd>{financialValue(row)}</dd>
        <span className={`analysis-state analysis-state-${row.status.replaceAll(" ", "-")}`}>{row.status}</span>
      </div>)}</dl>}
      <Evidence items={data.flags} empty="No financial or sector risk flags were triggered by the available checks." />
    </section>
    <div className="analysis-grid">
      <section className="analysis-panel"><h3>Conflicting findings across agents</h3>
        <Evidence items={data.conflicts} empty="The available findings triggered no disagreement checks." />
      </section>
      <section className="analysis-panel"><h3>Missing or outdated information</h3>
        <Evidence items={[...(quality.missing ?? []).map((item) => `Missing: ${item}`), ...(quality.outdated ?? [])]}
          empty={data.data_quality ? "No missing fields or stale observations were flagged." : "No separate coverage breakdown was saved."} />
      </section>
    </div>
    <section className="analysis-panel">
      <h3>Alternative scenarios</h3><p className="muted">{data.scenario_basis}</p>
      {data.scenarios.length ? <dl className="analysis-metrics analysis-scenarios">{data.scenarios.map((item) => <div key={item.label}>
        <dt>{item.label}</dt><dd>{item.price.toFixed(2)} {data.currency}</dd><span>{percent(item.change_pct)}</span>
      </div>)}</dl> : <p>Scenario values require a recent close and usable volatility.</p>}
    </section>
    <section className="analysis-panel">
      <h3>Uncertainty and limitations</h3>
      <p>Volatility and drawdown describe the observed price window. Unexpected events can produce moves outside the illustrated scenarios.</p>
      <Evidence items={data.limitations} />
      {data.metrics.as_of && <p className="muted">{data.metrics.source} · {data.metrics.sessions} daily observations through {data.metrics.as_of}</p>}
      {Boolean(data.sources?.length) && <ul className="analysis-source-links">
        {data.sources.map((source) => <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.label}</a></li>)}
      </ul>}
    </section>
  </div>;
}

const markets = ["ALL", "NASDAQ", "NYSE", "NSE", "BSE"];

export function RiskAnalysisPage() {
  const [query, setQuery] = useState("AAPL");
  const [market, setMarket] = useState("ALL");
  const [lookup, setLookup] = useState(null);
  const [company, setCompany] = useState({ ticker: "AAPL", market: "NASDAQ", company_name: "Apple Inc." });
  const [search, setSearch] = useState({});
  const [analysis, setAnalysis] = useState({ loading: true });

  useEffect(() => {
    if (!lookup) return;
    const controller = new AbortController();
    api.searchMarket(lookup.query, lookup.market, controller.signal, true).then((matches) => {
      if (controller.signal.aborted) return;
      const stocks = matches.filter((stock) => markets.includes(stock.market) && stock.market !== "ALL");
      const exact = stocks.filter((stock) => stock.ticker === lookup.query.toUpperCase());
      const preferred = exact.length ? exact : stocks;
      if (preferred.length === 1) {
        setSearch({});
        setAnalysis({ loading: true });
        setCompany(preferred[0]);
      } else {
        setSearch({ matches: preferred });
      }
    }).catch((error) => {
      if (!controller.signal.aborted) setSearch({ error: error.message });
    });
    return () => controller.abort();
  }, [lookup]);

  useEffect(() => {
    const controller = new AbortController();
    api.getCompanyRisk(company.ticker, company.market, controller.signal).then((data) => {
      if (!controller.signal.aborted) setAnalysis({ data });
    }).catch((error) => {
      if (!controller.signal.aborted) setAnalysis({ error: error.message });
    });
    return () => controller.abort();
  }, [company]);

  const result = analysis.data;
  return <section className="content">
    <div className="intro-block"><p className="muted">Select a company to assess its historical price volatility, drawdown and financial risks.</p></div>
    <form className="search-panel" onSubmit={(event) => {
      event.preventDefault();
      if (!query.trim()) return;
      setSearch({ loading: true });
      setLookup({ query: query.trim(), market });
    }}>
      <div className="search-input-wrap">
        <input aria-label="Company or ticker" placeholder="Company name or ticker"
          value={query} maxLength={80} onChange={(event) => setQuery(event.target.value)} required />
      </div>
      <select aria-label="Exchange" value={market} onChange={(event) => setMarket(event.target.value)}>
        {markets.map((value) => <option key={value} value={value}>{value === "ALL" ? "All exchanges" : value}</option>)}
      </select>
      <button className="btn primary" disabled={search.loading}>{search.loading ? "Searching…" : "Find company"}</button>
    </form>
    {search.error && <p role="alert">{search.error}</p>}
    {search.matches?.length === 0 && <p role="status">No matching company or ticker was found.</p>}
    {Boolean(search.matches?.length) && <section className="results-panel">
      <h3>Select a company</h3>
      {search.matches.map((stock) => <div className="result-row" key={`${stock.market}-${stock.ticker}`}>
        <div><strong>{stock.company_name}</strong><span>{stock.ticker} · {stock.market}</span></div>
        <button className="btn outline compact" type="button" onClick={() => {
          setSearch({});
          setAnalysis({ loading: true });
          setCompany(stock);
        }}>View risk</button>
      </div>)}
    </section>}
    {analysis.loading && <p role="status">Loading risk analysis for {company.ticker}…</p>}
    {analysis.error && <p role="alert">{analysis.error}</p>}
    {result && <>
      <div className="intro-block">
        <h2>{result.company.company_name || company.company_name || company.ticker}</h2>
        <p className="muted">{result.company.ticker} · {result.company.market}{result.year ? ` · FY${result.year}` : ""}</p>
      </div>
      <ResearchRisk data={result.assessment} />
    </>}
  </section>;
}
