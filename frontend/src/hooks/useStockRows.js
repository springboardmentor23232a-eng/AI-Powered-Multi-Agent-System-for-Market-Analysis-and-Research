import { useCallback, useEffect, useRef, useState } from 'react'
import { Market } from '../api'

// Per-stock data for the watchlist table, heatmap and KPI tiles, loaded lazily (a row asks when it scrolls into view).
// One technicals call (1M) gives price, day change, a 1-month sparkline and the 20-day trend; risk and news follow.
// Results are kept for 5 minutes and shared between the Dashboard and the Watchlist page.
const TTL = 5 * 60 * 1000
const cache = new Map() // key -> {at, data}
const listeners = new Set()
const queue = []
let running = 0
const MAX_PARALLEL = 3

export const rowKey = (s) => `${s.ticker}:${s.market}`

function publish() {
  listeners.forEach((fn) => fn())
}

function pump() {
  while (running < MAX_PARALLEL && queue.length) {
    const job = queue.shift()
    running++
    job().finally(() => {
      running--
      pump()
    })
  }
}

function set(key, patch) {
  const prev = cache.get(key)?.data || {}
  cache.set(key, { at: cache.get(key)?.at || Date.now(), data: { ...prev, ...patch } })
  publish()
}

const fail = (e) => ({ error: e?.message || 'unavailable' })

function load(stock) {
  const key = rowKey(stock)
  const hit = cache.get(key)
  if (hit && Date.now() - hit.at < TTL) return
  cache.set(key, { at: Date.now(), data: { tech: 'loading', risk: 'loading', news: 'loading' } })
  publish()
  const { ticker, market } = stock
  queue.push(() =>
    Market.technicals(ticker, market, '1M')
      .then((t) => {
        const closes = t.series.map((p) => p.close).filter((v) => v != null)
        const last = closes.at(-1), prev = closes.at(-2)
        set(key, {
          tech: {
            price: t.latest?.close ?? last,
            currency: t.currency,
            date: t.latest?.date,
            dayChange: last != null && prev ? last / prev - 1 : null,
            monthChange: t.trend?.period_return ?? null,
            closes,
            trend: t.ml_trend,
          },
        })
      })
      .catch((e) => set(key, { tech: fail(e) })),
  )
  queue.push(() =>
    Market.risk(ticker, market, '1Y')
      .then((r) => set(key, { risk: { level: r.overall_risk?.level, points: r.overall_risk?.total_points, max: r.overall_risk?.max_points } }))
      .catch((e) => set(key, { risk: fail(e) })),
  )
  queue.push(() =>
    Market.news(ticker, market, 20)
      .then((n) => set(key, { news: { label: n.items?.length ? n.overall?.label : 'unavailable', total: n.overall?.total ?? 0 } }))
      .catch((e) => set(key, { news: fail(e) })),
  )
  pump()
}

export function useStockRows() {
  const [, force] = useState(0)
  useEffect(() => {
    const fn = () => force((n) => n + 1)
    listeners.add(fn)
    return () => listeners.delete(fn)
  }, [])
  const get = useCallback((s) => cache.get(rowKey(s))?.data, [])
  return { get, load }
}

// Calls onVisible once when the element scrolls near the viewport
export function useVisible(onVisible) {
  const ref = useRef(null)
  const done = useRef(false)
  useEffect(() => {
    const el = ref.current
    if (!el || done.current) return
    if (!('IntersectionObserver' in window)) {
      done.current = true
      onVisible()
      return
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting) && !done.current) {
          done.current = true
          onVisible()
          io.disconnect()
        }
      },
      { rootMargin: '120px' },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [onVisible])
  return ref
}

export const RISK_SCORE = { Low: 1, Moderate: 2, Elevated: 3, High: 4 }
export const RISK_NAMES = ['Low', 'Moderate', 'Elevated', 'High']
