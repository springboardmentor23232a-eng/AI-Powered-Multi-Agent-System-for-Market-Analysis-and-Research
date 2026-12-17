import { useState } from 'react'
import { Card } from './ui'
import { label } from '../format'

// News & sentiment (Module 5). Used by the research page and the stock page.
// Facts (headline, publisher, link, date) come straight from Yahoo Finance; sentiment, event tags and
// explanations are automated interpretations and are labelled as such.

const SENTIMENT = {
  positive: { cls: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30', icon: '↗' },
  negative: { cls: 'bg-rose-500/15 text-rose-300 ring-rose-500/30', icon: '↘' },
  neutral: { cls: 'bg-white/5 text-beige-300 ring-white/15', icon: '→' },
  mixed: { cls: 'bg-amber-500/15 text-amber-200 ring-amber-500/30', icon: '↔' },
  unavailable: { cls: 'bg-white/5 text-beige-400 ring-white/10', icon: '–' },
}

export function SentimentBadge({ value, prefix, size = 'sm' }) {
  const s = SENTIMENT[value] || SENTIMENT.neutral
  const pad = size === 'lg' ? 'px-3 py-1 text-sm' : 'px-2 py-0.5 text-xs'
  return (
    <span className={`inline-flex items-center gap-1 rounded-full font-semibold capitalize ring-1 ${s.cls} ${pad}`}>
      {prefix && <span className="font-normal normal-case opacity-70">{prefix}:</span>}
      <span aria-hidden>{s.icon}</span>
      {value}
    </span>
  )
}

const dayFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
const day = (iso) => (iso ? dayFmt.format(new Date(iso)) : 'date not given')

function Chip({ children, tone = 'plain', title }) {
  const cls =
    tone === 'lime'
      ? 'bg-orange-500/15 text-orange-300 ring-orange-500/30'
      : tone === 'warn'
        ? 'bg-amber-500/15 text-amber-200 ring-amber-500/30'
        : tone === 'fig'
          ? 'bg-sky-500/10 text-sky-200 ring-sky-500/25'
          : 'bg-white/5 text-beige-300 ring-white/10'
  return (
    <span title={title} className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ${cls}`}>
      {children}
    </span>
  )
}

const figureTexts = (f) =>
  f ? [...(f.money || []), ...(f.percentages || []), ...(f.eps || [])].map((x) => x.text).concat(f.periods || []) : []

// A headline that links to its source in a new tab (plain text if Yahoo gave no link)
function SourceLink({ url, children, className = '' }) {
  if (!url) return <span className={className}>{children}</span>
  return (
    <a href={url} target="_blank" rel="noreferrer" className={`hover:text-orange-300 hover:underline ${className}`}>
      {children}
      <span className="ml-1 text-xs text-beige-500" aria-hidden>↗</span>
    </a>
  )
}

function NewsCard({ item, detailed, conflicted }) {
  const figs = figureTexts(item.figures)
  return (
    <li className="rounded-xl border border-ink-700 bg-ink-850 px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <SourceLink url={item.url} className="min-w-0 flex-1 font-medium text-beige-50">
          {item.title}
        </SourceLink>
        <SentimentBadge value={item.sentiment.label} />
      </div>
      <p className="mt-1 text-xs text-beige-400">
        {item.publisher || 'Unknown publisher'} · {day(item.published_at)}
        {!item.url && <span className="text-amber-300"> · no link given</span>}
      </p>
      <div className="mt-2 flex flex-wrap gap-1.5 empty:hidden">
        {item.content_type === 'press_release' && <Chip tone="lime" title="Issued by the company itself">Press release</Chip>}
        {item.content_type === 'third_party_release' && (
          <Chip title="A press-release feed item that was not issued by the company; it only mentions it">Third-party release</Chip>
        )}
        {item.events.map((e) => (
          <Chip key={e}>{label(e)}</Chip>
        ))}
        {figs.map((f) => (
          <Chip key={f} tone="fig" title="Key figure found in the headline or summary">
            {f}
          </Chip>
        ))}
        {item.uncertain && (
          <Chip tone="warn" title={`Language: ${item.uncertain_phrases.join(', ')}`}>
            Unconfirmed
          </Chip>
        )}
        {conflicted && <Chip tone="warn">Conflicting reports</Chip>}
      </div>
      {detailed && (
        <div className="mt-2 border-t border-ink-700 pt-2 text-xs text-beige-400">
          {item.summary && <p className="mb-1.5 text-beige-300">{item.summary}</p>}
          <p className="flex flex-wrap items-center gap-1.5">
            <span>Score {item.sentiment.score.toFixed(2)}.</span>
            {item.sentiment.matched_terms.length === 0 ? (
              <span>No finance sentiment words matched.</span>
            ) : (
              item.sentiment.matched_terms.map((m, i) => (
                <span
                  key={i}
                  className={`rounded px-1.5 py-0.5 ${m.polarity > 0 ? 'bg-emerald-500/10 text-emerald-300' : 'bg-rose-500/10 text-rose-300'}`}
                  title={m.negated ? 'Negated, so the meaning is flipped' : undefined}
                >
                  {m.negated ? 'not ' : ''}
                  {m.term} {m.polarity > 0 ? '+' : '−'}
                </span>
              ))
            )}
          </p>
          {item.sentiment.explanation && <p className="mt-1 text-beige-500">{item.sentiment.explanation}</p>}
        </div>
      )}
    </li>
  )
}

function Overall({ news }) {
  const o = news.overall
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <SentimentBadge value={o.label} prefix="Overall" size="lg" />
      <p className="text-sm text-beige-300">
        <b className="text-emerald-300">{o.positive}</b> positive · <b className="text-rose-300">{o.negative}</b> negative ·{' '}
        <b className="text-beige-100">{o.neutral}</b> neutral
        {(o.date_range || o.latest_date) && <span className="text-beige-500"> · {o.date_range || `latest ${day(o.latest_date)}`}</span>}
      </p>
    </div>
  )
}

function EventCards({ news, detailed }) {
  if (!news.event_summaries.length) return null
  return (
    <div>
      <p className="mb-2 text-xs uppercase tracking-wide text-beige-500">Key events · automated summary of the items below</p>
      <div className="grid gap-3 md:grid-cols-2">
        {news.event_summaries.map((e) => (
          <div key={e.event} className="rounded-xl border border-orange-500/20 bg-orange-500/[0.04] px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-orange-200">{e.label}</p>
              <span className="text-xs text-beige-400">
                {e.item_count} item{e.item_count !== 1 ? 's' : ''} · {e.date_range || day(e.latest_date)}
              </span>
            </div>
            <p className="mt-1.5 text-sm text-beige-100">{e.key_sentence || e.latest_headline}</p>
            <p className="mt-1.5 text-xs text-beige-300">
              <span className="font-semibold text-beige-200">Why it may matter to investors: </span>
              {e.why_it_matters}
            </p>
            <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs">
              {(e.sources || []).map((s) => (
                <SourceLink key={s.id} url={s.url} className="text-orange-300">
                  {s.publisher || 'source'} · {day(s.published_at)}
                </SourceLink>
              ))}
            </p>
            {detailed && (
              <p className="mt-1.5 text-[11px] text-beige-500">
                Tone: {e.positive} positive · {e.negative} negative · {e.neutral} neutral
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

function Announcements({ news }) {
  if (!Array.isArray(news.announcements)) return null // results stored before this field existed
  return (
    <div>
      <p className="mb-2 text-xs uppercase tracking-wide text-beige-500">Official announcements · press releases issued by the company</p>
      {news.announcements.length === 0 && (
        <p className="rounded-xl border border-ink-700 bg-ink-850 px-4 py-3 text-sm text-beige-300">
          No official company announcements in the retrieved news.
        </p>
      )}
      <ul className="space-y-2">
        {news.announcements.map((a) => {
          const figs = figureTexts(a.figures)
          return (
            <li key={a.item.id} className="rounded-xl border border-ink-700 bg-ink-850 px-4 py-3">
              <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
                <SourceLink url={a.item.url} className="min-w-0 flex-1 font-medium text-beige-50">
                  {a.item.title}
                </SourceLink>
                <SentimentBadge value={a.sentiment.label} />
              </div>
              <p className="mt-1 text-xs text-beige-400">
                {a.item.publisher || 'Unknown publisher'} · {day(a.item.published_at)}
              </p>
              <p className="mt-1.5 text-sm text-beige-200">{a.summary}</p>
              <div className="mt-2 flex flex-wrap gap-1.5 empty:hidden">
                {a.event && <Chip>{label(a.event)}</Chip>}
                {figs.map((f) => (
                  <Chip key={f} tone="fig">
                    {f}
                  </Chip>
                ))}
                {a.uncertain && <Chip tone="warn">Unconfirmed</Chip>}
              </div>
              <p className="mt-1.5 text-xs text-beige-300">
                <span className="font-semibold text-beige-200">Why it may matter: </span>
                {a.why_it_matters}
              </p>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function Conflicts({ news }) {
  const uncertain = news.uncertain_items || []
  if (!news.conflicts.length && !uncertain.length) return null
  return (
    <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-sm">
      <p className="font-semibold text-amber-200">Conflicting or uncertain reports</p>
      <ul className="mt-1.5 list-disc space-y-1.5 pl-5 text-beige-300">
        {news.conflicts.map((c, i) => (
          <li key={`c${i}`}>
            {c.description}
            <span className="mt-0.5 flex flex-wrap gap-x-3 text-xs">
              {(c.items || []).map((s) => (
                <SourceLink key={s.id} url={s.url} className="text-orange-300">
                  {s.publisher || 'source'} · {day(s.published_at)}
                </SourceLink>
              ))}
            </span>
          </li>
        ))}
        {uncertain.map((u) => (
          <li key={u.id}>
            Unconfirmed:{' '}
            <SourceLink url={u.url} className="text-orange-300">
              “{u.title}”
            </SourceLink>{' '}
            <span className="text-xs text-beige-500">
              ({u.publisher || 'unknown'}, {day(u.published_at)}) uses unconfirmed wording.
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// Items that name the stock only in passing: listed, but not counted in sentiment, events or conflicts
function AlsoMentions({ news }) {
  const items = news.also_mentions || []
  if (!items.length) return null
  return (
    <details className="rounded-xl border border-ink-700 bg-ink-900/60 px-4 py-2.5 text-sm">
      <summary className="cursor-pointer text-beige-300">
        Also mentions {news.subject || 'this stock'} <span className="text-beige-500">({items.length})</span>
      </summary>
      <p className="mt-2 text-xs text-beige-500">
        These only mention {news.subject || 'the stock'} in passing (not in the headline or opening sentence), so they are not
        counted in the sentiment, events or conflicts.
      </p>
      <ul className="mt-2 space-y-1.5">
        {items.map((i) => (
          <li key={i.id}>
            <SourceLink url={i.url} className="text-beige-200">
              {i.title}
            </SourceLink>
            <span className="block text-xs text-beige-500">
              {i.publisher || 'Unknown publisher'} · {day(i.published_at)}
            </span>
          </li>
        ))}
      </ul>
    </details>
  )
}

// `news` is the News Agent output. `limit`: items shown before "Show all" (null = all).
export default function NewsPanel({ news, detailed = false, limit = 5, className = '' }) {
  const [expanded, setExpanded] = useState(false)
  const items = news.items
  const shown = expanded || limit == null ? items : items.slice(0, limit)
  const conflicted = new Set(news.conflicts.flatMap((c) => c.item_ids))

  if (!items.length) {
    return (
      <Card title="News & sentiment" className={className} id="news">
        <p className="text-sm text-beige-300">
          News analysis unavailable: {news.data_gaps?.[0] || 'no recent news was found on Yahoo Finance.'} Nothing has been
          estimated in its place.
        </p>
        <div className="mt-3 empty:hidden">
          <AlsoMentions news={news} />
        </div>
      </Card>
    )
  }
  const trained = news.sentiment_method === 'trained model'
  const method = news.sentiment_method || 'lexicon'
  return (
    <Card
      title="News & sentiment"
      className={className}
      actions={<span className="text-xs text-beige-500">Yahoo Finance · {items.length} items</span>}
    >
      <div className="space-y-4">
        <Overall news={news} />
        <EventCards news={news} detailed={detailed} />
        <Conflicts news={news} />
        {detailed && <Announcements news={news} />}
        <div>
          {detailed && <p className="mb-2 text-xs uppercase tracking-wide text-beige-500">News and press releases · headline, publisher, link and date are facts from the source</p>}
          <ul className="space-y-2">
            {shown.map((i) => (
              <NewsCard key={i.id} item={i} detailed={detailed} conflicted={conflicted.has(i.id)} />
            ))}
          </ul>
        </div>
        <AlsoMentions news={news} />
        {limit != null && items.length > limit && (
          <button className="glass glass-ghost rounded-md px-3 py-1.5 text-xs" onClick={() => setExpanded((v) => !v)}>
            {expanded ? 'Show fewer' : `Show all ${items.length}`}
          </button>
        )}
        {detailed && news.data_gaps?.length > 0 && (
          <ul className="list-disc space-y-0.5 pl-5 text-xs text-amber-300">
            {news.data_gaps.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        )}
        <p className="text-xs text-beige-500">
          {news.disclaimer}{' '}
          {detailed ? (
            <>
              Sentiment method: <b className={trained ? 'text-orange-300' : 'text-beige-300'}>{method}</b> —{' '}
              {news.sentiment_model}.
            </>
          ) : (
            <>Sentiment from {method}.</>
          )}
          {news.removed_count > 0 && ` ${news.removed_count} duplicate or off-topic item(s) were left out.`}
        </p>
      </div>
    </Card>
  )
}
