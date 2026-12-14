import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import api, { errorMessage } from "../api";

const COLORS = { positive: "#16825c", negative: "#ca403a", neutral: "#64748b" };
const OFFICIAL_MESSAGES = {
  unsupported: "An official feed is unavailable for this listing.",
  source_unavailable: "The official feed is temporarily unavailable.",
  no_recent_results: "The official feed returned no recent matching announcements.",
};

function Chart({ title, children }) {
  return (
    <section className="min-w-0 rounded-lg border p-4">
      <h4 className="mb-2 text-sm font-semibold">{title}</h4>
      <ResponsiveContainer width="100%" height={230}>{children}</ResponsiveContainer>
    </section>
  );
}

function Article({ article }) {
  return (
    <article className="space-y-2 rounded-lg border p-4 text-sm">
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-600">
        <span>{article.source}</span>
        {article.published_at
          ? <time dateTime={article.published_at}>{new Date(article.published_at).toLocaleString()}</time>
          : article.updated_at
            ? <time dateTime={article.updated_at}>Feed updated {new Date(article.updated_at).toLocaleString()}</time>
            : <span>Publication date unavailable</span>}
        <span>{article.event}</span>
        <span className="font-semibold capitalize" style={{ color: COLORS[article.sentiment] }}>{article.sentiment}</span>
      </div>
      <h5 className="font-semibold">
        <a className="text-blue-700 hover:underline" href={article.url} target="_blank" rel="noopener noreferrer">{article.title}</a>
      </h5>
      {article.summary !== article.title && <p>{article.summary}</p>}
      <p className="text-gray-600"><strong>Why it may matter.</strong> {article.investor_relevance}</p>
      {article.uncertainty.length > 0 && (
        <ul className="list-disc pl-5 text-amber-800">
          {article.uncertainty.map((flag) => <li key={flag}>{flag}</li>)}
        </ul>
      )}
      {article.conflicts.map((report) => (
        <p key={report.url} className="text-amber-800">
          Possible conflicting report from {report.source}.{" "}
          <a className="underline" href={report.url} target="_blank" rel="noopener noreferrer">{report.title}</a>
        </p>
      ))}
    </article>
  );
}

export default function NewsAnalysis({ ticker }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [sentiment, setSentiment] = useState("");
  const [event, setEvent] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api.get(`/stocks/${encodeURIComponent(ticker)}/news-analysis`, { signal: controller.signal, timeout: 25000 })
      .then(({ data: result }) => { if (!controller.signal.aborted) setData(result); })
      .catch((err) => { if (!controller.signal.aborted) setError(errorMessage(err)); });
    return () => controller.abort();
  }, [ticker, attempt]);

  if (error) return (
    <div className="mt-5 text-sm">
      <p role="alert" className="text-red-700">{error}</p>
      <button className="mt-2 rounded-lg border px-3 py-1" onClick={() => { setError(""); setAttempt(attempt + 1); }}>
        Retry
      </button>
    </div>
  );
  if (!data) return <p role="status" className="mt-5 text-sm text-gray-500">Loading news and official announcements…</p>;

  const matches = (article) => (!sentiment || article.sentiment === sentiment) && (!event || article.event === event);
  const articles = data.articles.filter(matches);
  const official = data.official_announcements.filter(matches);
  const events = [...new Set([...data.articles, ...data.official_announcements].map((article) => article.event))].sort();
  const failed = Object.entries(data.sources).filter(([, state]) => state.status === "failed").map(([name]) => name);

  return (
    <div className="mt-5 space-y-5 text-gray-900">
      {failed.length > 0 && <p role="status" className="text-sm text-amber-800">Unavailable feeds — {failed.join(", ")}.</p>}
      <section>
        <h4 className="font-semibold">Media sentiment</h4>
        {data.overall_sentiment ? (
          <>
            <p className="mt-1 text-sm capitalize">{data.overall_sentiment} · {data.articles.length} recent articles</p>
            <div className="mt-2 grid grid-cols-3 gap-2">
              {data.distribution.map((row) => (
                <div key={row.sentiment} className="rounded-lg border p-3 text-sm">
                  <p className="font-semibold capitalize" style={{ color: COLORS[row.sentiment] }}>{row.sentiment}</p>
                  <p>{row.count} ({row.percentage}%)</p>
                </div>
              ))}
            </div>
          </>
        ) : <p className="text-sm text-gray-500">No recent matching articles are available.</p>}
      </section>
      {data.articles.length > 0 && (
        <div className="grid gap-3 xl:grid-cols-3">
          <Chart title="Sentiment distribution">
            <PieChart>
              <Pie data={data.distribution.filter((row) => row.count)} nameKey="sentiment" dataKey="count" innerRadius={42} outerRadius={75}>
                {data.distribution.filter((row) => row.count).map((row) => <Cell key={row.sentiment} fill={COLORS[row.sentiment]} />)}
              </Pie>
              <Tooltip /><Legend />
            </PieChart>
          </Chart>
          <Chart title="Sentiment by publication date (UTC)">
            {data.sentiment_over_time.length ? (
              <LineChart data={data.sentiment_over_time}>
                <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" /><YAxis allowDecimals={false} />
                <Tooltip /><Legend />
                {Object.entries(COLORS).map(([label, color]) => <Line key={label} dataKey={label} stroke={color} />)}
              </LineChart>
            ) : <p className="text-sm text-gray-500">Publication dates are unavailable.</p>}
          </Chart>
          <Chart title="Media coverage by corporate event">
            <BarChart data={data.event_distribution} layout="vertical" margin={{ right: 10 }}>
              <XAxis type="number" allowDecimals={false} /><YAxis type="category" dataKey="event" width={95} />
              <Tooltip /><Bar dataKey="count" name="Articles" fill="#2563eb" />
            </BarChart>
          </Chart>
        </div>
      )}
      <div className="flex flex-wrap gap-3 text-sm">
        <label>Sentiment{" "}
          <select className="rounded-lg border p-1 capitalize" value={sentiment} onChange={(e) => setSentiment(e.target.value)}>
            <option value="">All sentiments</option>
            {Object.keys(COLORS).map((label) => <option key={label} value={label}>{label}</option>)}
          </select>
        </label>
        <label>Event{" "}
          <select className="rounded-lg border p-1" value={event} onChange={(e) => setEvent(e.target.value)}>
            <option value="">All events</option>
            {events.map((label) => <option key={label}>{label}</option>)}
          </select>
        </label>
      </div>
      <section className="space-y-2">
        <h4 className="font-semibold">Recent media reports</h4>
        {articles.map((article) => <Article key={article.id} article={article} />)}
        {!articles.length && data.articles.length > 0 && <p className="text-sm text-gray-500">No reports match the filters.</p>}
      </section>
      <section className="space-y-2">
        <h4 className="font-semibold">Official announcements</h4>
        {official.map((article) => <Article key={article.id} article={article} />)}
        {OFFICIAL_MESSAGES[data.official_availability] && <p className="text-sm text-gray-500">{OFFICIAL_MESSAGES[data.official_availability]}</p>}
        {!official.length && data.official_availability === "available" && <p className="text-sm text-gray-500">No announcements match the filters.</p>}
      </section>
    </div>
  );
}
