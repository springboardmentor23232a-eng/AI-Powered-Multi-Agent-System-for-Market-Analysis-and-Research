import { useEffect, useState } from "react";
import { api } from "./api";

const fmt = (value) => value == null ? "Unavailable" : Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 });
const periods = ["1 Month", "3 Months", "6 Months", "1 Year", "5 Years"];

export function saveFile(filename, contents, mime = "text/plain") {
  const url = URL.createObjectURL(contents instanceof Blob ? contents : new Blob([contents], { type: mime }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const priceLabels = {
  latest_close: "Latest dataset close (USD)", return_pct: "Period return (%)",
  sma20: "SMA 20", sma50: "SMA 50", rsi14: "RSI 14",
  volatility_pct: "Annualized volatility (%)", max_drawdown_pct: "Max drawdown (%)",
  target_5d: "Linear trend in five sessions (USD)", trend_r2: "Trend R²",
};

function PriceChart({ bars, kind }) {
  const rows = bars.slice(-100);
  const min = Math.min(...rows.map((row) => row.low));
  const max = Math.max(...rows.map((row) => row.high));
  const volume = Math.max(1, ...rows.map((row) => row.volume));
  const y = (price) => 195 - (price - min) * 160 / (max - min || 1);
  const stride = 680 / rows.length;
  const x = (index) => 66 + stride * (index + .5);
  const width = Math.min(17, stride * .65);
  return <svg className="price-plot" viewBox="0 0 756 280" role="img" aria-label="Daily price chart and trading volume">
    {[min, (min + max) / 2, max].map((price, index) => <g key={index}>
      <line x1="66" x2="746" y1={y(price)} y2={y(price)} stroke="currentColor" opacity=".15" />
      <text x="4" y={y(price) + 4}>{fmt(price)}</text>
    </g>)}
    {kind === "line" && <polyline points={rows.map((row, i) => `${x(i)},${y(row.close)}`).join(" ")}
      fill="none" stroke="#61dbc3" strokeWidth="2" />}
    {rows.map((row, index) => {
      const color = row.close >= row.open ? "#61dbc3" : "#ff9b9b";
      return <g key={row.date}>
        <title>{`${row.date} | O ${row.open} H ${row.high} L ${row.low} C ${row.close} V ${row.volume}`}</title>
        {kind === "candles" && <>
          <line x1={x(index)} x2={x(index)} y1={y(row.high)} y2={y(row.low)} stroke={color} />
          <rect x={x(index) - width / 2} y={y(Math.max(row.open, row.close))} width={width}
            height={Math.max(1, Math.abs(y(row.close) - y(row.open)))} fill={color} />
        </>}
        <rect x={x(index) - width / 2} y={245 - row.volume / volume * 31} width={width} height={row.volume / volume * 31} fill={color} opacity=".6" />
      </g>;
    })}
    <text x="4" y="242">Volume</text>
    <text x="66" y="273">{rows[0].date}</text>
    <text x="746" y="273" textAnchor="end">{rows.at(-1).date}</text>
  </svg>;
}

export function PricePanel({ ticker, defaultPeriod = "1 Year", snapshot }) {
  const [period, setPeriod] = useState(periods.includes(defaultPeriod) ? defaultPeriod : "1 Year");
  const [kind, setKind] = useState("candles");
  const [state, setState] = useState({ loading: !snapshot, data: snapshot });
  useEffect(() => {
    if (snapshot) return;
    const controller = new AbortController();
    setState({ loading: true });
    api.getPrices(ticker, { period }, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ data }); })
      .catch((error) => {
        if (!controller.signal.aborted) {
          setState({
            error: error.status === 404
              ? `${ticker} is not in the bundled dataset catalog. Local price history (prices.csv) supports bundled dataset tickers.`
              : error.message
          });
        }
      });
    return () => controller.abort();
  }, [ticker, period, snapshot]);

  const { data, error, loading } = state;
  const bars = data?.bars ?? [];
  const fields = ["date", "open", "high", "low", "close", "volume"];
  return <section className="dataset-section">
    <h3>Daily prices and technical analysis</h3>
    <p className="muted">Local prices.csv · USD · Chart shows the latest 100 sessions of the selected range.</p>
    <div className="fundamental-controls">
      {!snapshot && <label>Analysis period<select value={period} onChange={(event) => setPeriod(event.target.value)}>
        {periods.map((label) => <option key={label}>{label}</option>)}
      </select></label>}
      <label>Chart type<select value={kind} onChange={(event) => setKind(event.target.value)}>
        <option value="candles">Candlestick</option><option value="line">Closing price</option>
      </select></label>
      <button className="btn outline" disabled={!bars.length} onClick={() => saveFile(`${ticker}-OHLCV.csv`,
        [fields.join(","), ...bars.map((row) => fields.map((key) => row[key]).join(","))].join("\n"), "text/csv")}>Download CSV</button>
    </div>
    {loading && <p role="status">Loading price data…</p>}
    {error && <p role="alert">{error}</p>}
    {data && !bars.length && <p>{data.status === "invalid"
      ? "prices.csv requires ticker, date, open, high, low, close and volume."
      : "No local daily prices for this company and range. See README.md for prices.csv setup."}</p>}
    {data?.discarded > 0 && <p className="muted">Skipped {data.discarded} invalid or duplicate rows.</p>}
    {bars.length > 0 && <>
      <PriceChart bars={bars} kind={kind} />
      <dl className="dataset-cards">{Object.entries(priceLabels).filter(([key]) => key !== "target_5d" && key !== "trend_r2").map(([key, label]) =>
        <div key={key}><dt>{label}</dt><dd>{fmt(data.metrics[key])}</dd></div>)}</dl>
      <details><summary>Latest daily bars</summary><div className="fundamental-table"><table>
        <thead><tr>{fields.map((key) => <th key={key}>{key}</th>)}</tr></thead>
        <tbody>{bars.slice(-10).reverse().map((row) => <tr key={row.date}>{fields.map((key) =>
          <td key={key}>{key === "date" ? row[key] : fmt(row[key])}</td>)}</tr>)}</tbody>
      </table></div></details>
    </>}
  </section>;
}

export function ModelBenchmark() {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  async function evaluate() {
    setBusy(true);
    try { setResult(await api.getModelMetrics()); } catch (error) { setResult({ error: error.message }); }
    finally { setBusy(false); }
  }
  return <section className="dataset-section">
    <h3>Model evaluation</h3>
    <button className="btn outline" disabled={busy} onClick={evaluate}>{busy ? "Evaluating…" : "Evaluate bundled Random Forest"}</button>
    {result?.error && <p role="alert">{result.error}</p>}
    {result && !result.error && <p>Historical holdout accuracy {fmt(100 * result.correct / result.holdout)}%
      ({result.correct}/{result.holdout}). Detected {result.negative_correct}/{result.negative_cases} non-profitable years.</p>}
  </section>;
}

export function RecordedSources() {
  const [state, setState] = useState({});
  useEffect(() => { api.getSources().then((data) => setState({ data })).catch((error) => setState({ error: error.message })); }, []);
  return <section className="content">
    <h2>Recorded data sources</h2>
    {state.error && <p role="alert">{state.error}</p>}
    {state.data?.length === 0 && <p>Save a research report to record its dataset sources.</p>}
    {state.data?.length > 0 && <div className="fundamental-table"><table>
      <thead><tr><th>Ticker</th><th>File</th><th>Data</th><th>Fiscal year</th><th>Recorded</th></tr></thead>
      <tbody>{state.data.map((row) => <tr key={row.document_id}>
        <td>{row.ticker}</td><td>{row.source}</td><td>{row.metadata?.data_type}</td>
        <td>{row.metadata?.year}</td><td>{new Date(row.timestamp).toLocaleString()}</td>
      </tr>)}</tbody>
    </table></div>}
  </section>;
}

export function PaperTrading() {
  const [companies, setCompanies] = useState([]);
  const [portfolio, setPortfolio] = useState(null);
  const [ticker, setTicker] = useState("AAPL");
  const [through, setThrough] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [side, setSide] = useState("BUY");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    Promise.all([api.getDatasetCompanies(), api.getPortfolio()])
      .then(([catalog, state]) => { setCompanies(catalog); setPortfolio(state); })
      .catch((err) => setError(err.message));
  }, []);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const order = await api.placePaperOrder({ ticker, quantity: Number(quantity), side, through: through || null });
      setNotice(`Paper order recorded at ${fmt(order.price)} USD using the ${order.price_date} close.`);
      setPortfolio(await api.getPortfolio());
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return <section className="content dataset-dashboard">
    <section className="dataset-section">
      <h2>Paper trading</h2>
      <p className="muted">Simulated orders use the latest eligible closing price in prices.csv. Positions are tracked in USD with no cash or fee simulation.</p>
      <form className="fundamental-controls" onSubmit={submit}>
        <label>Company<select value={ticker} onChange={(event) => setTicker(event.target.value)}>
          {companies.map((company) => <option key={company.ticker}>{company.ticker}</option>)}
        </select></label>
        <label>Order side<select value={side} onChange={(event) => setSide(event.target.value)}>
          <option value="BUY">Buy</option><option value="SELL">Sell</option>
        </select></label>
        <label>Shares<input type="number" min="1" max="1000000" step="1" required value={quantity} onChange={(event) => setQuantity(event.target.value)} /></label>
        <label>Price date cutoff<input type="date" value={through} onChange={(event) => setThrough(event.target.value)} /></label>
        <button className="btn primary" disabled={busy || !companies.length}>Record paper order</button>
      </form>
      {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    </section>
    {portfolio && <>
      <section className="dataset-section"><h3>Portfolio holdings</h3>
        {portfolio.holdings.length === 0 ? <p>No paper holdings yet.</p> : <div className="fundamental-table"><table>
          <thead><tr><th>Ticker</th><th>Shares</th><th>Average cost (USD)</th><th>Cost basis (USD)</th></tr></thead>
          <tbody>{portfolio.holdings.map((row) => <tr key={row.ticker}><td>{row.ticker}</td>
            <td>{row.quantity}</td><td>{fmt(row.average_price)}</td><td>{fmt(row.cost_basis)}</td></tr>)}</tbody>
        </table></div>}
      </section>
      <section className="dataset-section"><h3>Order history</h3>
        {portfolio.orders.length === 0 ? <p>No paper orders yet.</p> : <div className="fundamental-table"><table>
          <thead><tr><th>Ticker</th><th>Side</th><th>Shares</th><th>Price (USD)</th><th>Total (USD)</th><th>Dataset close date</th><th>Recorded</th></tr></thead>
          <tbody>{portfolio.orders.map((row) => <tr key={row.order_id}><td>{row.ticker}</td><td>{row.side}</td>
            <td>{row.quantity}</td><td>{fmt(row.price)}</td><td>{fmt(row.total)}</td><td>{row.price_date}</td>
            <td>{new Date(row.created_at).toLocaleString()}</td></tr>)}</tbody>
        </table></div>}
      </section>
    </>}
  </section>;
}
