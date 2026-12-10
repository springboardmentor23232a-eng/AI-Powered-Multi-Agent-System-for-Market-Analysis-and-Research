import { useMemo, useState } from 'react'

import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApiData } from '../../hooks/useApiData'
import { formatDateTime, formatNumber } from '../../utils/format'
import Plot from '../charts/Plot'
import { Alert, Card } from '../ui'
import { AboutCard, Badge, FindingsCard, IssuesCard } from './common'
import { SIGNAL_STYLE } from './styles'

const OVERALL = {
  positive: { text: 'Positive news flow', style: SIGNAL_STYLE.positive },
  negative: { text: 'Negative news flow', style: SIGNAL_STYLE.negative },
  neutral: { text: 'Neutral news flow', style: SIGNAL_STYLE.neutral },
  insufficient_data: { text: 'Not enough news', style: SIGNAL_STYLE.neutral },
}

const SENTIMENT_BADGE = {
  positive: 'bg-emerald-100 text-emerald-800',
  neutral: 'bg-slate-100 text-slate-600',
  negative: 'bg-red-100 text-red-800',
}

const FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'positive', label: 'Positive' },
  { key: 'neutral', label: 'Neutral' },
  { key: 'negative', label: 'Negative' },
  { key: 'official', label: 'Official filings' },
]

function SentimentBar({ counts }) {
  const total = counts.positive + counts.neutral + counts.negative
  if (!total) return null
  const parts = [
    ['positive', 'bg-emerald-500'],
    ['neutral', 'bg-slate-300'],
    ['negative', 'bg-red-500'],
  ]
  return (
    <div>
      <div className="flex h-3 overflow-hidden rounded-full" role="img"
        aria-label={`${counts.positive} positive, ${counts.neutral} neutral, ${counts.negative} negative`}>
        {parts.map(([key, color]) => counts[key] > 0 && (
          <div key={key} className={color} style={{ width: `${(counts[key] / total) * 100}%` }} />
        ))}
      </div>
      <p className="mt-1 text-xs text-slate-600">
        {counts.positive} positive · {counts.neutral} neutral · {counts.negative} negative
      </p>
    </div>
  )
}

function TimelineChart({ timeline }) {
  const data = useMemo(() => [{
    type: 'bar',
    name: 'Average sentiment',
    x: timeline.map((p) => p.date),
    y: timeline.map((p) => p.average_score),
    text: timeline.map((p) => `${p.articles} stor${p.articles === 1 ? 'y' : 'ies'}`),
    hovertemplate: '%{x}<br>score %{y:.2f}<br>%{text}<extra></extra>',
    marker: { color: timeline.map((p) => (p.average_score > 0.25 ? '#10b981' : p.average_score < -0.25 ? '#ef4444' : '#94a3b8')) },
  }], [timeline])
  // One bar per day: a category axis keeps days evenly spaced and the bars wide.
  const layout = useMemo(() => ({
    xaxis: { type: 'category' },
    yaxis: { range: [-1, 1], zeroline: true, zerolinecolor: '#94a3b8', title: { text: 'score' } },
    showlegend: false,
    hovermode: 'closest',
  }), [])
  return <Plot data={data} layout={layout} height={220} label="Sentiment by day" />
}

function Article({ article }) {
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <a href={article.url} target="_blank" rel="noreferrer" className="font-medium text-slate-900 hover:text-indigo-700 hover:underline">
          {article.title}
        </a>
        <span className="flex shrink-0 gap-1">
          {article.kind === 'official' && <Badge className="bg-sky-100 text-sky-800">Official filing</Badge>}
          <Badge className={SENTIMENT_BADGE[article.sentiment]}>
            {article.sentiment} {article.kind === 'news' && formatNumber(article.sentiment_score)}
          </Badge>
        </span>
      </div>
      <p className="mt-0.5 text-xs text-slate-500">
        {article.publisher} · {formatDateTime(article.published_at)}
        {article.relevance === 'summary' && ' · company named in the summary only (half weight)'}
        {article.also_reported_by.length > 0 && ` · also reported by ${article.also_reported_by.join(', ')}`}
      </p>
      {article.summary && <p className="mt-1 text-sm text-slate-700">{article.summary}</p>}
      <div className="mt-1 flex flex-wrap items-center gap-1 text-xs">
        {article.events.map((e) => <Badge key={e} className="bg-indigo-50 text-indigo-700">{e.replaceAll('_', ' ')}</Badge>)}
        {article.uncertain && (
          <Badge className="bg-amber-100 text-amber-800">unconfirmed: “{article.uncertainty_terms.join('”, “')}”</Badge>
        )}
        {article.sentiment_reasons.length > 0 && (
          <span className="text-slate-500">Why: {article.sentiment_reasons.join(', ')}</span>
        )}
      </div>
    </li>
  )
}

export default function NewsPanel({ market, ticker }) {
  const { token } = useAuth()
  const [filter, setFilter] = useState('all')
  const { data: result, error, loading } = useApiData(`news/${market}/${ticker}`, () =>
    api.getNewsAnalysis(token, market, ticker),
  )

  if (loading) return <p className="text-sm text-slate-500">Running the news and sentiment agent…</p>
  if (error) return <Alert>{error}</Alert>
  if (result.status !== 'success') {
    return (
      <div className="space-y-6">
        <Card title="News and sentiment"><Alert>{result.summary}</Alert></Card>
        <IssuesCard issues={result.data_issues} />
      </div>
    )
  }

  const overall = OVERALL[result.overall_sentiment]
  const shown = result.articles.filter((a) =>
    filter === 'all' ? true : filter === 'official' ? a.kind === 'official' : a.kind === 'news' && a.sentiment === filter,
  )

  return (
    <div className="space-y-6">
      <Card title="News and sentiment" description={`Stories from the last ${result.lookback_days} days that name the company.`}>
        <div className="flex flex-wrap items-center gap-3">
          <span className={`inline-block rounded-lg border px-3 py-1 text-sm font-semibold ${overall.style}`}>{overall.text}</span>
          {result.average_score !== null && (
            <span className="text-sm text-slate-600">Weighted score {formatNumber(result.average_score)} (−1 to +1)</span>
          )}
        </div>
        <p className="mt-3 text-sm leading-relaxed text-slate-700">{result.summary}</p>
        <div className="mt-3 max-w-md"><SentimentBar counts={result.counts} /></div>
        <p className="mt-2 text-xs text-slate-500">
          {result.articles_found} stories in the feed · {result.articles_used} used · {result.articles_excluded} left out
          (older than {result.lookback_days} days or not about the company) · {result.official_filings} official filing(s)
        </p>
        <details className="mt-2 text-xs text-slate-600">
          <summary className="cursor-pointer select-none">How sentiment is measured</summary>
          <p className="mt-1">{result.method}</p>
        </details>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Sentiment by day" description="Average score of the stories published each day.">
          {result.timeline.length ? <TimelineChart timeline={result.timeline} /> : <p className="text-sm text-slate-500">No dated news stories.</p>}
        </Card>
        <Card title="Key events" description="What the stories and filings are about, newest first.">
          {result.events.length === 0 ? (
            <p className="text-sm text-slate-500">No earnings, deals, regulatory or management events found.</p>
          ) : (
            <ul className="space-y-2 text-sm" aria-label="Key events">
              {result.events.slice(0, 8).map((e, i) => (
                <li key={`${e.url}-${i}`} className="flex gap-2">
                  <span className="w-24 shrink-0 text-xs text-slate-500">{e.date}</span>
                  <span>
                    <Badge className="mr-1 bg-indigo-50 text-indigo-700">{e.label}</Badge>
                    {e.kind === 'official' && <Badge className="mr-1 bg-sky-100 text-sky-800">official</Badge>}
                    {e.uncertain && <Badge className="mr-1 bg-amber-100 text-amber-800">unconfirmed</Badge>}
                    <a href={e.url} target="_blank" rel="noreferrer" className="hover:underline">{e.title}</a>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {result.conflicts.length > 0 && (
        <Card title="Conflicting reports" description="Stories on the same topic that read in opposite directions within a week.">
          <ul className="space-y-3 text-sm" aria-label="Conflicting reports">
            {result.conflicts.map((c) => (
              <li key={c.topic} className="rounded-lg border border-amber-200 bg-amber-50 p-3">
                <p className="font-medium text-amber-900">{c.description}</p>
                <p className="mt-1 text-emerald-800">+ <a href={c.positive_url} target="_blank" rel="noreferrer" className="underline">{c.positive_title}</a></p>
                <p className="text-red-800">− <a href={c.negative_url} target="_blank" rel="noreferrer" className="underline">{c.negative_title}</a></p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card title="Stories and filings">
        <div role="tablist" aria-label="Filter stories" className="mb-2 flex flex-wrap gap-1 text-sm">
          {FILTERS.map((f) => (
            <button key={f.key} type="button" role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)}
              className={`rounded-md px-3 py-1 ${filter === f.key ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}>
              {f.label}
            </button>
          ))}
        </div>
        {shown.length === 0 ? (
          <p className="text-sm text-slate-500">Nothing in this group.</p>
        ) : (
          <ul className="divide-y divide-slate-100" aria-label="News stories">
            {shown.map((a) => <Article key={a.url} article={a} />)}
          </ul>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <FindingsCard findings={result.findings} />
        <div className="space-y-6">
          <IssuesCard issues={result.data_issues} />
          <AboutCard result={result} />
        </div>
      </div>
    </div>
  )
}
