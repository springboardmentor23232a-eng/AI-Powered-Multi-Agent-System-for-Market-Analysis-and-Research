import { useEffect, useState } from "react";
import { api } from "./api";
import { PricePanel } from "./ResearchExtras";

const colors = ["#68c7f0", "#f4be70", "#b2a0f7", "#78d9ae", "#ed8f9c", "#f9945d"];
const fmt = (value, suffix = "") => value == null ? "Unavailable" : value.toLocaleString(undefined, {
  maximumFractionDigits: 2,
}) + suffix;
const labels = {
  close: "Latest close", sma20: "SMA 20", sma50: "SMA 50", sma200: "SMA 200", ema12: "EMA 12",
  ema26: "EMA 26", rsi14: "RSI 14", macd_value: "MACD", macd_signal: "Signal",
  volatility_pct: "20d annualized volatility", score: "Above SMA50 score",
};

const QUICK_STOCKS = [
  { ticker: "AAPL", company_name: "Apple Inc.", market: "NASDAQ" },
  { ticker: "MSFT", company_name: "Microsoft Corporation", market: "NASDAQ" },
  { ticker: "NVDA", company_name: "NVIDIA Corporation", market: "NASDAQ" },
  { ticker: "TCS.NS", company_name: "Tata Consultancy Services", market: "NSE" },
  { ticker: "RELIANCE.NS", company_name: "Reliance Industries", market: "NSE" },
  { ticker: "INFY.NS", company_name: "Infosys Limited", market: "NSE" },
];

function deriveSignals(latest) {
  if (!latest) return { conditions: [], signalSummary: null };
  const conditions = [];
  const bullish = [];
  const bearish = [];
  if (latest.sma50 != null) {
    if (latest.close > latest.sma50) {
      conditions.push(`Last close (${fmt(latest.close)}) is above SMA50 (${fmt(latest.sma50)})`);
      bullish.push("price above SMA50");
    } else {
      conditions.push(`Last close (${fmt(latest.close)}) is at or below SMA50 (${fmt(latest.sma50)})`);
      bearish.push("price at or below SMA50");
    }
  }
  if (latest.sma20 != null) {
    if (latest.close > latest.sma20) {
      conditions.push(`Last close (${fmt(latest.close)}) is above SMA20 (${fmt(latest.sma20)})`);
      bullish.push("price above SMA20");
    } else {
      conditions.push(`Last close (${fmt(latest.close)}) is at or below SMA20 (${fmt(latest.sma20)})`);
      bearish.push("price at or below SMA20");
    }
  }
  let rsiExtreme = null;
  if (latest.rsi14 != null) {
    if (latest.rsi14 >= 70) {
      conditions.push(`RSI14 is overbought at ${fmt(latest.rsi14)} (70+)`);
      rsiExtreme = "overbought";
    } else if (latest.rsi14 <= 30) {
      conditions.push(`RSI14 is oversold at ${fmt(latest.rsi14)} (30 or below)`);
      rsiExtreme = "oversold";
    } else {
      conditions.push(`RSI14 is neutral at ${fmt(latest.rsi14)} (between 30 and 70)`);
    }
  }
  if (latest.macd_signal != null && latest.macd_value != null) {
    if (latest.macd_value > latest.macd_signal) {
      conditions.push(`MACD (${fmt(latest.macd_value)}) is above its signal line (${fmt(latest.macd_signal)})`);
      bullish.push("MACD above signal");
    } else {
      conditions.push(`MACD (${fmt(latest.macd_value)}) is at or below its signal line (${fmt(latest.macd_signal)})`);
      bearish.push("MACD at or below signal");
    }
  }
  let signalSummary = null;
  if (bullish.length || bearish.length) {
    if (bullish.length && !bearish.length && rsiExtreme !== "overbought") {
      signalSummary = {
        direction: "upward",
        label: "Upward trend signals",
        explanation: `Observed indicators point upward (${bullish.join(", ")}). Technical indicators describe historical market conditions and are not guaranteed predictions.`,
      };
    } else if (bearish.length && !bullish.length && rsiExtreme !== "oversold") {
      signalSummary = {
        direction: "downward",
        label: "Downward trend signals",
        explanation: `Observed indicators point downward (${bearish.join(", ")}). Technical indicators describe historical market conditions and are not guaranteed predictions.`,
      };
    } else {
      const cues = [];
      if (bullish.length) cues.push(`upward cues (${bullish.join(", ")})`);
      if (bearish.length) cues.push(`downward cues (${bearish.join(", ")})`);
      if (rsiExtreme === "overbought") cues.push(`overbought RSI14 (${fmt(latest.rsi14)})`);
      if (rsiExtreme === "oversold") cues.push(`oversold RSI14 (${fmt(latest.rsi14)})`);
      signalSummary = {
        direction: "mixed",
        label: "Mixed signals",
        explanation: `Observed indicators show mixed signals combining ${cues.join(" and ")}. Technical indicators describe historical market conditions and are not guaranteed predictions.`,
      };
    }
  }
  return { conditions, signalSummary };
}

function Chart({ title, rows, series, forecast = false }) {
  const values = rows.flatMap((row) => series.map((key) => row[key])).filter(Number.isFinite);
  if (values.length < 2) return null;
  const min = forecast ? 0 : Math.min(...values);
  const max = forecast ? 100 : Math.max(...values);
  const x = (index) => 62 + 660 * index / Math.max(1, rows.length - 1);
  const y = (value) => 135 - 112 * (value - min) / (max - min || 1);
  return <figure className="module4-chart">
    <figcaption>{title}</figcaption>
    <svg viewBox="0 0 742 164" role="img" aria-label={title}>
      {[min, (min + max) / 2, max].map((tick, index) => <g key={index}>
        <line x1="62" x2="722" y1={y(tick)} y2={y(tick)} stroke="currentColor" opacity=".17" />
        <text x="3" y={y(tick) + 4}>{fmt(tick, forecast ? "%" : "")}</text>
      </g>)}
      {series.map((key, index) => {
        const path = rows.map((row, i) => Number.isFinite(row[key])
          ? `${i === 0 || !Number.isFinite(rows[i - 1][key]) ? "M" : "L"}${x(i)},${y(row[key])}` : "").join(" ");
        return <path key={key} d={path} fill="none" stroke={colors[index % colors.length]} strokeWidth="2" strokeDasharray={forecast ? "5 4" : undefined} />;
      })}
      {forecast && Number.isFinite(rows[0]?.[series[0]]) && (
        <g>
          <circle cx={x(0)} cy={y(rows[0][series[0]])} r="5" fill="#78d9ae" stroke="#0b1220" strokeWidth="2" />
          <text x={x(0) + 8} y={Math.max(16, y(rows[0][series[0]]) - 8)}>Day 1 (next session)</text>
        </g>
      )}
      <text x="62" y="157">{rows[0].date}</text>
      <text x="722" y="157" textAnchor="end">{rows.at(-1).date}</text>
    </svg>
    <ul className="dataset-legend">
      {series.map((key, index) =>
        <li key={key}><span style={{ background: colors[index % colors.length] }} />{labels[key] ?? key}</li>)}
      {forecast && <li><span style={{ background: "#78d9ae", borderRadius: "50%" }} />Day 1 next-session prediction (observed inputs); dashed curve = conditional trend scores</li>}
    </ul>
  </figure>;
}

export function TechnicalAnalysis({
  ticker,
  market,
  snapshot,
  loadOnOpen = true,
  reportCreatedAt,
  onOpenEvaluation,
}) {
  const [requested, setRequested] = useState(loadOnOpen);
  const [state, setState] = useState({});
  useEffect(() => {
    setRequested(loadOnOpen);
    setState({});
  }, [ticker, market, snapshot, loadOnOpen]);

  useEffect(() => {
    if (!requested || snapshot || !ticker) return;
    const controller = new AbortController();
    setState({ loading: true });
    api.getTechnical(ticker, market, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ data }); })
      .catch((error) => { if (!controller.signal.aborted) setState({ error: error.message }); });
    return () => controller.abort();
  }, [ticker, market, requested, snapshot]);

  const data = snapshot ?? state.data;
  const result = data?.forecast;
  const next = result?.next_session;
  const latest = data?.latest;
  const history = data?.history?.map((row) => ({ ...row, volatility_pct: row.volatility20 == null ? null : row.volatility20 * 100 })) ?? [];
  const latestCardRow = latest ? { ...latest, volatility_pct: latest.volatility20 == null ? null : latest.volatility20 * 100 } : null;
  const fallbackSignals = deriveSignals(latest);
  const conditions = data?.conditions?.length ? data.conditions : fallbackSignals.conditions;
  const signalSummary = data?.signal_summary ?? fallbackSignals.signalSummary;
  const regime = (above) => above ? "Above SMA50" : "At or below SMA50";
  const isLiveOnOldReport = !snapshot && !loadOnOpen && Boolean(data);

  return <section className="dataset-section module4-panel" aria-label="Module 4 Technical Analysis">
    <header className="module4-heading">
      <div>
        <h3>Technical Analysis</h3>
        {data?.company_name && <p className="muted">{data.company_name} ({data.ticker || ticker})</p>}
      </div>
      {latest && <span>{data?.ticker || ticker} · {fmt(latest.close)} {data.currency} · Last completed session: {data.as_of}</span>}
    </header>
    {!requested && !snapshot && (
      <div className="module4-empty-notice">
        <p className="muted">This saved report does not include a stored Module 4 technical snapshot.</p>
        <button className="btn outline" onClick={() => setRequested(true)}>Load current technical analysis</button>
      </div>
    )}
    {state.loading && <p role="status">Loading daily technical analysis…</p>}
    {(state.error || data?.reason) && (
      <div className="module4-reason" role="status">
        <strong>Notice:</strong> {state.error || data.reason}
      </div>
    )}
    {latest && <>
      <p className="muted">
        Source: {data.source_url ? <a href={data.source_url} target="_blank" rel="noreferrer">{data.source}</a> : data.source}
        {data.retrieved_at ? ` · Retrieved ${new Date(data.retrieved_at).toUTCString()}` : ""}
        {data.fallback ? " · Historical local fallback (dated to last available observation)." : " · Completed daily OHLCV bars."}
      </p>
      {isLiveOnOldReport && (
        <div className="module4-stale-banner">
          Current technical analysis loaded using newer market data as of <strong>{data.as_of}</strong>
          {reportCreatedAt ? ` (newer than saved report from ${new Date(reportCreatedAt).toLocaleDateString()})` : ""}.
        </div>
      )}

      {signalSummary && (
        <div className={`module4-signal-summary signal-${signalSummary.direction}`}>
          <div>
            <span className="kicker">OBSERVED INDICATOR SUMMARY</span>
            <h4>{signalSummary.label}</h4>
          </div>
          <p>{signalSummary.explanation}</p>
        </div>
      )}

      {next && <div className="module4-next">
        <div>
          <span className="kicker">NEXT-SESSION RESULT ({next.date})</span>
          <strong>{regime(next.above_sma50)}</strong>
          <p>{result.model} · Last session: {data.as_of} · Source: {data.source}</p>
        </div>
        <div>
          <span className="kicker">ABOVE-SMA50 CLASS SCORE</span>
          <strong>{fmt(next.score_above * 100, "%")}</strong>
          <p>One-session-ahead decision tree score</p>
        </div>
        <div>
          <span className="kicker">SCENARIO HORIZON</span>
          <strong>{result.horizon_days} calendar days</strong>
          <p>{result.volatility_pct >= result.volatility_threshold_pct ? "At or above" : "Below"} {result.volatility_threshold_pct}% threshold ({fmt(result.volatility_pct, "%")} 20d vol)</p>
          {onOpenEvaluation && (
            <button type="button" className="text-button" onClick={onOpenEvaluation} style={{ marginTop: 6 }}>
              View Module 4 evaluation →
            </button>
          )}
        </div>
      </div>}

      <dl className="dataset-cards">{["close", "sma20", "sma50", "sma200", "ema12", "ema26", "rsi14", "macd_value", "macd_signal", "volatility_pct"].map((key) =>
        <div key={key}>
          <dt>{labels[key]}</dt>
          <dd>{fmt(latestCardRow[key], key === "volatility_pct" ? "%" : "")}</dd>
        </div>)}</dl>

      <Chart title="Historical close with SMA & EMA overlays" rows={history} series={["close", "sma20", "sma50", "sma200", "ema12", "ema26"]} />

      <div className="dataset-split">
        <Chart title="Relative strength index (RSI 14)" rows={history} series={["rsi14"]} />
        <Chart title="MACD and signal line" rows={history} series={["macd_value", "macd_signal"]} />
      </div>
      <Chart title="20-session annualized historical volatility (%)" rows={history} series={["volatility_pct"]} />

      {conditions.length > 0 && (
        <div>
          <h4>Predefined technical conditions</h4>
          <ul>{conditions.map((item, idx) => <li key={idx}>{item}</li>)}</ul>
        </div>
      )}

      {result && <>
        <Chart title={`${result.horizon_days}-day conditional trend scenario (Above SMA50 score, %)`} rows={result.scenario.map((row) => ({
          ...row, score: row.score_above * 100,
        }))} series={["score"]} forecast />
        <p className="muted">
          The decision tree was trained for <strong>one session ahead only</strong>. Day 1 ({next.date}) is the next-session prediction using observed market inputs.
          Later points are conditional trend scores—not predicted prices or multi-day accuracy claims—assuming {result.assumption.toLowerCase()}
          A {result.volatility_threshold_pct}% annualized 20-session volatility cutoff selects 7 calendar days (&ge;25%) or 30 calendar days (&lt;25%).
        </p>
        <details><summary>Scenario by weekday ({result.horizon_days}-calendar-day horizon)</summary>
          <div className="fundamental-table"><table>
            <thead><tr><th>Date</th><th>Role</th><th>Classification</th><th>Above SMA50 score</th></tr></thead>
            <tbody>{result.scenario.map((row, index) => <tr key={row.date} className={index === 0 ? "scenario-day1-row" : ""}>
              <td>{row.date}</td>
              <td>{index === 0 ? "Next-session prediction (observed inputs)" : "Conditional trend score (flat close, zero range)"}</td>
              <td>{regime(row.above_sma50)}</td>
              <td>{fmt(row.score_above * 100, "%")}</td>
            </tr>)}</tbody>
          </table></div>
        </details>
      </>}
    </>}
  </section>;
}

export function Module4Evaluation() {
  const [state, setState] = useState({ loading: true });
  useEffect(() => {
    let active = true;
    api.getTechnicalModelMetrics()
      .then((data) => { if (active) setState({ data }); })
      .catch((error) => { if (active) setState({ error: error.message }); });
    return () => { active = false; };
  }, []);

  if (state.loading) return <section className="dataset-section"><p role="status">Loading Module 4 evaluation metrics…</p></section>;
  if (state.error) return <section className="dataset-section"><p role="alert">{state.error}</p></section>;

  const { data } = state;
  return (
    <section className="dataset-section module4-panel" aria-label="Module 4 Model Evaluation">
      <header className="module4-heading">
        <div>
          <span className="kicker">MODULE 4 EVALUATION</span>
          <h3>Next-session regime classifier evaluation</h3>
        </div>
        <span>Test window: {data.test_start} to {data.test_end}</span>
      </header>

      <div className="dataset-audit">
        <strong>Target definition</strong>
        <p>
          <strong>{data.target}</strong> — binary classification of whether tomorrow&apos;s closing price finishes above tomorrow&apos;s 50-day Simple Moving Average (SMA50) versus at or below SMA50.
          Because daily closes stay on the same side of SMA50 on ~93.5% of consecutive sessions, overall accuracy is dominated by regime persistence.
        </p>
      </div>

      <div className="module4-next">
        <div>
          <span className="kicker">SELECTED DECISION TREE (OVERALL)</span>
          <strong>{(data.test_accuracy * 100).toFixed(2)}%</strong>
          <p>Held-out accuracy ({data.model_name})</p>
        </div>
        <div>
          <span className="kicker">PERSISTENCE BASELINE</span>
          <strong>{(data.persistence_test_accuracy * 100).toFixed(2)}%</strong>
          <p>Carrying prior session&apos;s SMA50 regime forward</p>
        </div>
        <div>
          <span className="kicker">ACTUAL REGIME CHANGES</span>
          <strong>{(data.regime_change_accuracy * 100).toFixed(2)}%</strong>
          <p>Decision tree accuracy on SMA50 crossover days</p>
        </div>
      </div>

      <div>
        <h4>Validation-based selection across four notebook models</h4>
        <p className="muted" style={{ marginBottom: 10 }}>
          Four candidate classifiers were compared on the validation split in the Module 4 notebook. The Decision tree achieved the highest validation accuracy ({(data.validation_accuracy * 100).toFixed(2)}%) and was exported to <code>backend/data/module4_best_model.joblib</code>.
        </p>
        <div className="fundamental-table">
          <table>
            <thead>
              <tr>
                <th>Notebook model</th>
                <th>Validation accuracy</th>
                <th>Held-out overall</th>
                <th>Regime-change accuracy</th>
                <th>Selection status</th>
              </tr>
            </thead>
            <tbody>
              {data.candidate_models.map((item) => (
                <tr key={item.name}>
                  <td><strong>{item.name}</strong></td>
                  <td>{item.validation_accuracy != null ? `${(item.validation_accuracy * 100).toFixed(2)}%` : "Not stored in artifact"}</td>
                  <td>{item.test_accuracy != null ? `${(item.test_accuracy * 100).toFixed(2)}%` : "—"}</td>
                  <td>{item.regime_change_accuracy != null ? `${(item.regime_change_accuracy * 100).toFixed(2)}%` : "—"}</td>
                  <td>{item.selected ? "Selected (validation winner)" : item.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <details>
        <summary>10 input features used in exact notebook order</summary>
        <ol>{data.feature_columns.map((col) => <li key={col}><code>{col}</code></li>)}</ol>
      </details>
    </section>
  );
}

export function TechnicalAnalysisPage({
  initialTicker = "AAPL",
  initialMarket = "NASDAQ",
  defaultPeriod = "1 Year",
  onAddToWatchlist,
}) {
  const [query, setQuery] = useState("");
  const [searchMarket, setSearchMarket] = useState(initialMarket || "ALL");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchNotice, setSearchNotice] = useState("");

  const [ticker, setTicker] = useState(initialTicker || "AAPL");
  const [market, setMarket] = useState(initialMarket || "NASDAQ");
  const [companyName, setCompanyName] = useState("");
  const [manualTicker, setManualTicker] = useState(initialTicker || "AAPL");
  const [tab, setTab] = useState("analysis");
  const [refreshNonce, setRefreshNonce] = useState(0);

  async function handleSearch(event) {
    event.preventDefault();
    const cleaned = query.trim();
    if (!cleaned) return;
    setSearching(true);
    setSearchNotice("");
    try {
      const results = await api.searchMarket(cleaned, searchMarket);
      if (results.length > 0) {
        setSearchResults(results);
      } else {
        const catalog = await api.getDatasetCompanies().catch(() => []);
        const localMatches = catalog.filter((item) =>
          (searchMarket === "ALL" || item.market === searchMarket) &&
          [item.ticker, item.company_name].some((v) => v.toLowerCase().includes(cleaned.toLowerCase()))
        );
        setSearchResults(localMatches);
        if (localMatches.length === 0) {
          setSearchNotice("No matching companies were found. You can also enter a ticker symbol directly below.");
        }
      }
    } catch (err) {
      const catalog = await api.getDatasetCompanies().catch(() => []);
      const localMatches = catalog.filter((item) =>
        [item.ticker, item.company_name].some((v) => v.toLowerCase().includes(cleaned.toLowerCase()))
      );
      setSearchResults(localMatches);
      if (!localMatches.length) {
        setSearchNotice(err.message || "Search failed.");
      }
    } finally {
      setSearching(false);
    }
  }

  function selectStock(stock) {
    setTicker(stock.ticker);
    setManualTicker(stock.ticker);
    setMarket(stock.market || "ALL");
    setCompanyName(stock.company_name || "");
    setSearchResults([]);
    setSearchNotice("");
  }

  function applyManualTicker(event) {
    event.preventDefault();
    const cleaned = manualTicker.trim().toUpperCase();
    if (!cleaned) return;
    setTicker(cleaned);
    setMarket(searchMarket);
    setCompanyName("");
    setRefreshNonce((n) => n + 1);
  }

  return (
    <section className="content">
      <div className="intro-block">
        <span className="kicker">MODULE 4 · TECHNICAL ANALYSIS AGENT</span>
        <h2>Technical Analysis</h2>
        <p className="muted">
          Inspect completed daily OHLCV price trends, moving averages, RSI, MACD, historical volatility, and next-session SMA50 regime classifications.
        </p>
      </div>

      <form className="search-panel" onSubmit={handleSearch}>
        <div className="search-input-wrap">
          <span>⌕</span>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by company name or ticker (e.g. Apple, AAPL, TCS, Infosys)"
          />
        </div>
        <select aria-label="Market filter" value={searchMarket} onChange={(e) => setSearchMarket(e.target.value)}>
          <option value="ALL">All Markets</option>
          <option value="NASDAQ">NASDAQ (US)</option>
          <option value="NYSE">NYSE (US)</option>
          <option value="NSE">NSE (India)</option>
          <option value="BSE">BSE (India)</option>
        </select>
        <button className="btn primary" disabled={searching}>
          {searching ? "Searching…" : "Search"}
        </button>
      </form>

      <div className="quick-chips">
        <span className="chip-label">Quick Select:</span>
        {QUICK_STOCKS.map((stk) => (
          <button
            type="button"
            key={stk.ticker}
            className="quick-chip"
            onClick={() => selectStock(stk)}
          >
            {stk.company_name} ({stk.ticker})
          </button>
        ))}
      </div>

      {searchNotice && <p className="muted" role="status" style={{ marginTop: 10 }}>{searchNotice}</p>}

      {searchResults.length > 0 && (
        <div className="results-panel">
          <div className="section-heading">
            <h3>Search matches ({searchResults.length})</h3>
            <span className="muted">Select a company to run technical analysis</span>
          </div>
          {searchResults.map((stk) => (
            <div className="result-row" key={`${stk.ticker}-${stk.market}`}>
              <div>
                <strong>{stk.company_name}</strong>
                <span>{stk.ticker} · {stk.exchange || stk.market} · {stk.market}</span>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn outline compact" onClick={() => selectStock(stk)}>
                  Analyze →
                </button>
                {onAddToWatchlist && (
                  <button type="button" className="btn outline compact" onClick={() => onAddToWatchlist(stk)}>
                    ＋ Watchlist
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <form className="fundamental-controls" style={{ marginTop: 18 }} onSubmit={applyManualTicker}>
        <label>
          Ticker symbol
          <input value={manualTicker} onChange={(e) => setManualTicker(e.target.value)} placeholder="AAPL" />
        </label>
        <label>
          Market / exchange
          <select value={searchMarket} onChange={(e) => { setSearchMarket(e.target.value); setMarket(e.target.value); }}>
            <option value="ALL">All / Auto</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
          </select>
        </label>
        <div className="dataset-actions">
          <button type="submit" className="btn primary">Run technical analysis</button>
          <button type="button" className="btn outline" onClick={() => setRefreshNonce((n) => n + 1)}>
            ↻ Refresh
          </button>
          {onAddToWatchlist && (
            <button
              type="button"
              className="btn outline"
              onClick={() => onAddToWatchlist({ ticker, company_name: companyName || ticker, market: market === "ALL" ? "NASDAQ" : market })}
            >
              Add to watchlist
            </button>
          )}
        </div>
      </form>

      <div className="research-tabs" aria-label="Technical analysis views">
        {[["analysis", "Technical analysis"], ["local", "Local price history"], ["model", "Model evaluation"]].map(([key, label]) => (
          <button
            type="button"
            key={key}
            className={`btn ${tab === key ? "primary" : "outline"}`}
            aria-pressed={tab === key}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "analysis" && (
        <TechnicalAnalysis
          key={`${ticker}-${market}-${refreshNonce}`}
          ticker={ticker}
          market={market}
          onOpenEvaluation={() => setTab("model")}
        />
      )}
      {tab === "local" && <PricePanel key={ticker} ticker={ticker} defaultPeriod={defaultPeriod} />}
      {tab === "model" && <Module4Evaluation />}
    </section>
  );
}
