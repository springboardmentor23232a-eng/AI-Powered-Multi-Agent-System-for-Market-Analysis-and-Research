import { useEffect, useState } from "react";
import { api } from "./api";

const companyKey = (value) => value.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim()
  .replace(/(?: (?:inc|corp|corporation|ltd|limited|plc))+$/, "");

const markets = ["ALL", "NSE", "BSE", "NASDAQ", "NYSE"];
const dateLabel = (stamp) => new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium", timeStyle: "short",
}).format(new Date(stamp));

function CorporateEvents({ official, events, conflicts }) {
  if (!official && !events) return null;
  return <>
    <section className="dataset-section" aria-label="Official company announcements">
      <h3>Official company announcements</h3>
      {official?.reason && <p>{official.reason}</p>}
      {official?.source_url && <a href={official.source_url} target="_blank" rel="noreferrer">Open official disclosure portal</a>}
      {official?.items.length > 0 ? <ul className="news-sentiment-list">{official.items.map((item) => <li key={item.url}>
        <div>
          <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a>
          <p className="muted">{item.publisher} · Filed <time dateTime={item.published_at}>{item.published_at}</time></p>
          <p>{item.summary}</p>
        </div>
      </li>)}</ul> : official?.status === "empty" && !official.reason && <p>No matching 8-K events were returned for the past 90 days.</p>}
    </section>
    <section className="dataset-section" aria-label="Corporate events reported in news">
      <h3>Corporate events reported in news</h3>
      {Boolean(conflicts?.length) && <ul>{conflicts.map(({ subject, sources }) => <li key={sources.map((item) => item.url).join("|")}>
        Possible disagreement on approval status for {subject}. {sources.map((item) =>
          <span key={item.url}> <a href={item.url} target="_blank" rel="noreferrer">{item.publisher}</a></span>)}
      </li>)}</ul>}
      {events?.length ? <ul className="news-sentiment-list">{events.map((item) => <li key={item.url}>
        <div>
          <strong>{item.categories.join(" · ")}</strong>
          <p><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></p>
          <p className="muted">{item.publisher ?? "Publisher unavailable"} · <time dateTime={item.published_at}>{dateLabel(item.published_at)}</time> · {item.uncertain ? "Tentative publisher report" : "Publisher report"}</p>
        </div>
      </li>)}</ul> : <p>No earnings, acquisition, or regulatory events were identified in the retrieved headlines.</p>}
    </section>
  </>;
}

export function NewsSentimentResults({ data }) {
  if (!data) return <p className="muted">This report was saved without a news snapshot.</p>;

  return <div className="news-sentiment-results">
    <p className="muted">
      {data.ticker} · {data.source}
      {data.retrieved_at && <> · Retrieved <time dateTime={data.retrieved_at}>{dateLabel(data.retrieved_at)}</time></>}
    </p>
    {data.reason && <p role="status">{data.reason}</p>}
    {data.model && <p className="muted">{data.model} sentiment labels are based on headline text.</p>}
    <CorporateEvents official={data.official_announcements} events={data.events} conflicts={data.conflicting_reports} />
    {data.items.length > 0 && <h3>Recent financial news</h3>}
    {data.items.length > 0 && <ul className="news-sentiment-list">
      {data.items.map((item) => <li key={item.url}>
        <div>
          <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a>
          <p className="muted">
            {item.publisher ?? "Publisher unavailable"} · <time dateTime={item.published_at}>{dateLabel(item.published_at)}</time>
          </p>
        </div>
        <span className={`news-sentiment-label ${item.sentiment ?? ""}`}>{item.sentiment ?? "Unclassified"}</span>
      </li>)}
    </ul>}
  </div>;
}

export function NewsSentimentPage({ onStartResearch }) {
  const [ticker, setTicker] = useState("AAPL");
  const [market, setMarket] = useState("NASDAQ");
  const [request, setRequest] = useState({ ticker: "AAPL", market: "NASDAQ" });
  const [state, setState] = useState({ loading: true });
  const [official, setOfficial] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      let stock = request;
      if (request.query) {
        const matches = await api.searchMarket(request.query, request.market, controller.signal, true);
        const normalized = request.query.toUpperCase();
        const exact = matches.filter((item) => item.ticker === normalized);
        const names = matches.filter((item) => companyKey(item.company_name) === companyKey(request.query));
        const preferred = exact.length ? exact : names.length ? names : matches;
        if (preferred.length !== 1) {
          if (!controller.signal.aborted) setState(preferred.length
            ? { matches: preferred }
            : { error: "No matching company or ticker found in the selected exchange." });
          return;
        }
        stock = preferred[0];
      }
      if (controller.signal.aborted) return;
      api.getOfficialDisclosures(stock.ticker, stock.market, controller.signal)
        .then((data) => { if (!controller.signal.aborted) setOfficial(data); })
        .catch(() => {
          if (!controller.signal.aborted) setOfficial({ items: [], reason: "Official disclosures could not be loaded." });
        });
      const data = await api.getNewsSentiment(stock.ticker, stock.market, controller.signal);
      if (!controller.signal.aborted) setState({ data, companyName: stock.company_name });
    }
    load().catch((error) => { if (!controller.signal.aborted) setState({ error: error.message }); });
    return () => controller.abort();
  }, [request]);

  function search(event) {
    event.preventDefault();
    if (!ticker.trim()) return;
    setState({ loading: true });
    setOfficial(null);
    setRequest({ query: ticker.trim(), market });
  }

  async function saveReport() {
    const data = state.data;
    setSaving(true);
    try {
      await onStartResearch({ ticker: data.ticker, market: data.market, company_name: state.companyName || data.ticker });
    } finally {
      setSaving(false);
    }
  }

  return <section className="content">
    <div className="intro-block"><p className="muted">Read recent company headlines and the model’s sentiment labels.</p></div>
    <form className="fundamental-controls" onSubmit={search}>
      <label>Company or ticker<input value={ticker} onChange={(event) => setTicker(event.target.value)}
        placeholder="NVIDIA or NVDA" maxLength={80} required /></label>
      <label>Exchange<select value={market} onChange={(event) => setMarket(event.target.value)}>
        {markets.map((value) => <option key={value} value={value}>{value === "ALL" ? "All exchanges" : value}</option>)}
      </select></label>
      <button className="btn primary" type="submit" disabled={saving}>Find news</button>
      {state.data?.items.length > 0 && <button className="btn outline" type="button"
        disabled={saving} onClick={saveReport}>{saving ? "Saving…" : "Save research report"}</button>}
    </form>
    {state.loading && <p role="status">Loading recent news…</p>}
    {state.error && <p role="alert">{state.error}</p>}
    {state.matches && <section aria-label="Matching companies">
      <h3>Select a company</h3>
      <ul className="news-sentiment-list">{state.matches.map((stock) => <li key={`${stock.market}-${stock.ticker}`}>
        <button type="button" className="text-button" onClick={() => {
          setState({ loading: true });
          setOfficial(null);
          setTicker(stock.ticker);
          setRequest(stock);
        }}>{stock.company_name} · {stock.ticker} · {stock.exchange}</button>
      </li>)}</ul>
    </section>}
    {state.data && <NewsSentimentResults data={{ ...state.data, official_announcements: official ?? { items: [], reason: "Loading official disclosures…" } }} />}
  </section>;
}
