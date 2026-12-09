import { useEffect, useState } from "react";
import { api } from "./api";
import { ModelBenchmark } from "./ResearchExtras";
import { FundamentalAnalysis } from "./FundamentalAnalysis";

export function MarketDataView({ initialTicker = "AAPL", initialMarket, onAddToWatchlist, onStartResearch }) {
  const [companies, setCompanies] = useState([]);
  const [query, setQuery] = useState("");
  const [ticker, setTicker] = useState(initialTicker);
  const [market, setMarket] = useState(initialMarket);
  const [liveLookupTicker, setLiveLookupTicker] = useState("");
  const [liveLookupMarket, setLiveLookupMarket] = useState(initialMarket || "ALL");
  const [tab, setTab] = useState("fundamental");
  const [year, setYear] = useState(null);
  const [catalogError, setCatalogError] = useState("");
  const [state, setState] = useState({ loading: true });

  useEffect(() => {
    const controller = new AbortController();
    api.getDatasetCompanies(controller.signal).then(setCompanies).catch((error) => {
      if (!controller.signal.aborted) setCatalogError(error.message);
    });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setState((previous) => ({ ticker, market, loading: true, fiscalYears:
      previous.ticker === ticker && previous.market === market ? previous.fiscalYears : [] }));
    const filters = {};
    if (year != null) filters.year = year;
    if (market) Object.assign(filters, { market, source: "live" });
    api.getFundamentals(ticker, filters, controller.signal).then((data) => {
      if (!controller.signal.aborted) setState({ ticker, market, data, fiscalYears: data.fiscal_years });
    }).catch((error) => {
      if (!controller.signal.aborted) setState((previous) => ({ ...previous, loading: false, error: error.message }));
    });
    return () => controller.abort();
  }, [ticker, year, market]);

  const matches = companies.filter((item) =>
    [item.ticker, item.company_name].some((value) => value.toLowerCase().includes(query.trim().toLowerCase()))
  );
  const data = state.ticker === ticker && state.market === market && (year === null || state.data?.year === year)
    ? state.data : null;
  const selected = data?.company ?? companies.find((item) => item.ticker === ticker);
  const fiscalYears = state.fiscalYears ?? [];

  function handleLiveLookup(event) {
    event.preventDefault();
    const cleaned = liveLookupTicker.trim().toUpperCase();
    if (!cleaned) return;
    setTicker(cleaned);
    setMarket(liveLookupMarket || "ALL");
    setYear(null);
  }

  return (
    <section className="content">
      <div className="intro-block">
        <h2>Fundamental Analysis</h2>
        <p className="muted">{market ? "Explore annual statements from Yahoo Finance." : "Explore annual statements in the bundled financial dataset."}</p>
      </div>
      <div className="fundamental-controls">
        <label>Find in bundled CSV
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Apple or AAPL" />
        </label>
        <label>Company
          <select value={ticker} onChange={(event) => { setTicker(event.target.value); setYear(null); setMarket(undefined); }}>
            {!matches.some((item) => item.ticker === ticker) && <option value={ticker}>{ticker}</option>}
            {matches.map((item) => <option key={item.ticker} value={item.ticker}>{item.ticker} — {item.company_name}</option>)}
          </select>
        </label>
        <label>Fiscal year
          <select value={year ?? ""} disabled={!fiscalYears.length} onChange={(event) => setYear(event.target.value ? Number(event.target.value) : null)}>
            <option value="">Latest available</option>
            {fiscalYears.map((fy) => <option key={fy} value={fy}>FY{fy}</option>)}
          </select>
        </label>
        <div className="dataset-actions">
          <button className="btn outline" disabled={!selected} onClick={() => onAddToWatchlist(selected)}>Add to watchlist</button>
          {!market && selected?.market && selected.market !== "OTC" && (
            <button className="btn outline" onClick={() => { setMarket(selected.market); setYear(null); }}>
              View Yahoo Finance statements
            </button>
          )}
          {market && companies.some((item) => item.ticker === ticker) && (
            <button className="btn outline" onClick={() => { setMarket(undefined); setYear(null); }}>
              View bundled statements
            </button>
          )}
          <button className="btn primary" disabled={!data} onClick={() => onStartResearch({ ...data.company, fiscal_year: data.year, source: market || data.company.source_url ? "live" : undefined })}>Save research report</button>
        </div>
      </div>
      <form className="fundamental-controls" onSubmit={handleLiveLookup}>
        <label>Yahoo Finance ticker (outside CSV)
          <input value={liveLookupTicker} onChange={(event) => setLiveLookupTicker(event.target.value)} placeholder="e.g. TSLA, TCS, INFY" />
        </label>
        <label>Exchange
          <select value={liveLookupMarket} onChange={(event) => setLiveLookupMarket(event.target.value)}>
            <option value="ALL">All / Auto</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
          </select>
        </label>
        <div className="dataset-actions">
          <button type="submit" className="btn outline" disabled={!liveLookupTicker.trim()}>Load Yahoo Finance statements</button>
        </div>
      </form>
      {catalogError && <p role="alert">{catalogError}</p>}
      {query && !matches.length && <p role="status">No companies in the bundled dataset match this search. Use Yahoo Finance lookup above for external tickers.</p>}
      {state.loading && <p role="status">Loading {ticker}…</p>}
      {state.error && <p role="alert">{state.error}</p>}
      <div className="research-tabs" aria-label="Fundamental analysis views">
        {[["fundamental", "Fundamental analysis"], ["model", "Model evaluation"]].map(([key, label]) =>
          <button type="button" key={key} className={`btn ${tab === key ? "primary" : "outline"}`} aria-pressed={tab === key} onClick={() => setTab(key)}>{label}</button>)}
      </div>
      {tab === "fundamental" && data && <FundamentalAnalysis key={`${data.company.ticker}-${data.year}-${market || "csv"}`} data={data} />}
      {tab === "model" && <ModelBenchmark />}
    </section>
  );
}
