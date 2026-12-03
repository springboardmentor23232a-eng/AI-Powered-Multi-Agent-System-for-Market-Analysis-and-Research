import { vi } from 'vitest'

const SOURCE = { provider: 'Yahoo Finance (via yfinance)', url: 'https://finance.yahoo.com/quote/X', retrieved_at: '2026-12-03T10:00:00Z', note: null }

const SEARCH_DATA = [
  { ticker: 'RELIANCE', market: 'NSE', name: 'Reliance Industries Limited', exchange: 'NSE' },
  { ticker: 'RELIANCE', market: 'BSE', name: 'Reliance Industries Limited', exchange: 'BSE' },
  { ticker: 'AAPL', market: 'NASDAQ', name: 'Apple Inc.', exchange: 'NASDAQ' },
]

function priceHistory(market, ticker) {
  const closes = [100, 102, 101, 105, 110]
  return {
    ticker, market, currency: market === 'NSE' || market === 'BSE' ? 'INR' : 'USD', period: '1Y',
    bars: closes.map((close, i) => ({
      date: `2026-11-2${i}`, open: close - 1, high: close + 2, low: close - 2, close, adj_close: close, volume: 1000 + i,
    })),
    quality: {
      rows_received: 6, rows_returned: 5, usable: true,
      issues: [{ code: 'duplicate_dates', severity: 'warning', message: 'Some dates appeared more than once.', affected_rows: 1, examples: ['2026-11-21'] }],
    },
    source: SOURCE,
  }
}

function profile(market, ticker) {
  return {
    ticker, market, name: ticker === 'AAPL' ? 'Apple Inc.' : 'Reliance Industries Limited', exchange: market,
    sector: 'Energy', industry: 'Oil & Gas Refining & Marketing', country: 'India', currency: 'INR',
    website: 'https://www.ril.com', description: 'A large Indian conglomerate.', employees: 389414, market_cap: 18e12, source: SOURCE,
  }
}

function financials(market, ticker) {
  const periods = ['2026-03-31', '2025-03-31']
  return {
    ticker, market, currency: 'INR',
    income_statement: { periods, items: [{ key: 'total_revenue', label: 'Total revenue', values: [10e12, 9e12] }] },
    balance_sheet: { periods, items: [{ key: 'total_assets', label: 'Total assets', values: [20e12, 18e12] }] },
    cash_flow: { periods: [], items: [] },
    missing_items: ['Diluted EPS'],
    source: SOURCE,
  }
}

// A tiny in-memory imitation of the backend, used by the frontend tests.
// It answers fetch() calls the same way the real FastAPI endpoints do.
export function installFakeBackend() {
  const state = {
    users: {}, // email -> password
    preferences: { default_market: 'NSE', analysis_period: '1Y', updated_at: '2026-01-01T00:00:00Z' },
    watchlist: [],
    nextId: 1,
    requests: [], // stock data requests, so tests can check what was asked for
  }
  const json = (status, body) =>
    Promise.resolve(new Response(body === null ? null : JSON.stringify(body), { status }))

  const fetchMock = vi.fn((url, { method = 'GET', headers = {}, body } = {}) => {
    const path = new URL(url).pathname.replace('/api/v1', '')
    const authed = headers.Authorization === 'Bearer valid-token'

    if (path === '/auth/register' && method === 'POST') {
      const { email, password } = JSON.parse(body)
      if (state.users[email]) return json(409, { detail: 'Email is already registered' })
      state.users[email] = password
      return json(201, { user_id: 1, email, created_at: '2026-01-01T00:00:00Z' })
    }
    if (path === '/auth/login' && method === 'POST') {
      const form = new URLSearchParams(body)
      if (state.users[form.get('username')] !== form.get('password'))
        return json(401, { detail: 'Incorrect email or password' })
      return json(200, { access_token: 'valid-token', token_type: 'bearer', expires_in: 3600 })
    }
    if (!authed) return json(401, { detail: 'Could not validate credentials' })

    if (path === '/auth/me') return json(200, { user_id: 1, email: 'alice@example.com', created_at: '2026-01-01T00:00:00Z' })
    if (path === '/users/me/preferences') {
      if (method === 'PUT') Object.assign(state.preferences, JSON.parse(body))
      return json(200, state.preferences)
    }
    if (path === '/watchlist' && method === 'GET') return json(200, state.watchlist)
    if (path === '/watchlist' && method === 'POST') {
      const { ticker, market } = JSON.parse(body)
      if (state.watchlist.some((s) => s.ticker === ticker && s.market === market))
        return json(409, { detail: `${ticker} (${market}) is already saved` })
      const stock = { saved_stock_id: state.nextId++, ticker, market, created_at: '2026-01-01T00:00:00Z' }
      state.watchlist.unshift(stock)
      return json(201, stock)
    }
    if (path.startsWith('/watchlist/') && method === 'DELETE') {
      const id = Number(path.split('/')[2])
      state.watchlist = state.watchlist.filter((s) => s.saved_stock_id !== id)
      return json(204, null)
    }
    if (path === '/research/history') return json(200, { items: [], total: 0, limit: 20, offset: 0 })

    // ---- Module 2: stocks ----
    if (path === '/stocks/search') {
      const params = new URL(url).searchParams
      const q = params.get('q').toLowerCase()
      const market = params.get('market')
      const found = SEARCH_DATA.filter((s) => (s.ticker.toLowerCase().includes(q) || s.name.toLowerCase().includes(q)) && (!market || s.market === market))
      return json(200, found)
    }
    const stock = path.match(/^\/stocks\/([A-Z]+)\/([^/]+)\/(history|profile|financials)$/)
    if (stock) {
      const [, market, ticker, kind] = stock
      if (ticker.startsWith('NOSUCH')) return json(404, { detail: `No price data found for ${ticker}` })
      state.requests.push({ kind, market, ticker, period: new URL(url).searchParams.get('period') })
      if (kind === 'history') return json(200, priceHistory(market, ticker))
      if (kind === 'profile') return json(200, profile(market, ticker))
      return json(200, financials(market, ticker))
    }
    return json(404, { detail: 'Not Found' })
  })

  vi.spyOn(globalThis, 'fetch').mockImplementation(fetchMock)
  return { state, fetchMock }
}

export function storeValidSession() {
  localStorage.setItem('sra.session', JSON.stringify({ token: 'valid-token', expiresAt: Date.now() + 3_600_000 }))
}
