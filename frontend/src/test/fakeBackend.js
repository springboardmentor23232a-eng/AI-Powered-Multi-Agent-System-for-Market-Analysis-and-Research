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

function fundamentalResult(market, ticker) {
  const base = {
    agent: 'fundamental_analysis', version: '1.0', ticker, market, generated_at: '2026-12-03T10:00:00Z',
    limitations: ['This is research support, not investment advice.'], sources: [SOURCE],
  }
  if (ticker === 'NEWLISTING') {
    return {
      ...base, status: 'unavailable', company_name: null, sector: null, currency: null, price: null, price_date: null,
      overall: 'insufficient_data', summary: `Fundamental analysis is unavailable: no statements for ${ticker}.`,
      metrics: [], history: [], peers: { group: null, rows: [], ranks: {}, note: 'No data.' }, findings: [], data_issues: [],
    }
  }
  const metric = (key, label, category, value, unit, assessment, signal) => ({
    key, label, category, value, unit, formula: `${label} formula`, inputs: { a: 1, b: 2 }, fiscal_year: 2026,
    assessment, signal, provider_value: null, note: null,
  })
  return {
    ...base, status: 'success', company_name: 'Reliance Industries Limited', sector: 'Energy', currency: 'INR',
    price: 1335.7, price_date: '2026-12-03', overall: 'mixed',
    summary: 'Revenue changed by 9.6% in FY2026. Overall the fundamentals look mixed.',
    metrics: [
      metric('revenue_growth', 'Revenue growth (YoY)', 'growth', 0.096, 'percent', 'moderate', 'neutral'),
      metric('net_margin', 'Net profit margin', 'profitability', 0.076, 'percent', 'moderate', 'neutral'),
      metric('debt_to_equity', 'Debt to equity', 'financial_health', 0.44, 'times', 'strong', 'positive'),
      metric('pe', 'Price / earnings (P/E)', 'valuation', 22.4, 'times', 'fair', 'neutral'),
    ],
    history: [
      { fiscal_year: 2026, period_end: '2026-03-31', revenue: 10.57e12, net_income: 0.81e12, operating_income: 1.2e12, revenue_growth: 0.096, net_margin: 0.076, operating_margin: 0.11, return_on_equity: 0.092, debt_to_equity: 0.44 },
      { fiscal_year: 2025, period_end: '2025-03-31', revenue: 9.65e12, net_income: 0.70e12, operating_income: 1.1e12, revenue_growth: null, net_margin: 0.072, operating_margin: 0.11, return_on_equity: 0.09, debt_to_equity: 0.45 },
    ],
    peers: {
      group: 'Indian oil and gas',
      rows: [
        { ticker: 'RELIANCE', name: 'Reliance', is_target: true, pe: 22, pb: 1.9, roe: 0.087, net_margin: 0.068, debt_to_equity: 0.44, revenue_growth: 0.3 },
        { ticker: 'ONGC', name: 'ONGC', is_target: false, pe: 5.7, pb: 0.8, roe: 0.12, net_margin: 0.05, debt_to_equity: 0.5, revenue_growth: 0.1 },
      ],
      ranks: { roe: '2 of 2', pe: '2 of 2' },
      note: 'Peer figures are trailing values.',
    },
    findings: [{ category: 'Growth', text: 'Growth is mixed or average.', kind: 'interpretation', signal: 'neutral' }],
    data_issues: [{ code: 'balance_sheet_gap', severity: 'info', message: 'Assets differ from liabilities + equity.' }],
  }
}

const REPORT = {
  title: 'Infosys Limited (INFY, NSE): research report', company_name: 'Infosys Limited', ticker: 'INFY', market: 'NSE', period: '6M',
  currency: 'INR', generated_at: '2026-12-23T10:00:05Z',
  summary: { text: 'Infosys closed at 1,106.00 INR.', method: 'rules', model: null, note: 'Written by fixed rules.' },
  sections: [
    { key: 'overview', title: 'Company overview', status: 'complete', claims: [{ text: 'The last closing price was 1,106.00 INR.', kind: 'fact', signal: 'neutral', sources: [1] }], tables: [] },
    { key: 'fundamental', title: 'Fundamental analysis', status: 'unavailable', claims: [{ text: 'Data source unavailable.', kind: 'fact', signal: 'neutral', sources: [] }], tables: [] },
    { key: 'technical', title: 'Technical analysis', status: 'complete', claims: [], tables: [{ title: 'Indicators', kind: 'calculated', columns: ['Indicator', 'Value'], rows: [['RSI 14', '45.60']], sources: [1] }] },
    { key: 'conflicts', title: 'Conflicting findings', status: 'complete', claims: [{ text: 'The analyses disagree.', kind: 'interpretation', signal: 'negative', sources: [1, 2] }], tables: [] },
  ],
  chart: { dates: ['2026-12-22', '2026-12-23'], close: [1100, 1106], sma50: [1120, 1119], sma200: [null, null] },
  gaps: ['Fundamental analysis: Data source unavailable.'], limitations: ['Past prices only.'],
  sources: [
    { id: 1, kind: 'market_data', title: 'Yahoo Finance', url: 'https://finance.yahoo.com/quote/INFY.NS', published_at: null, retrieved_at: '2026-12-23T10:00:00Z' },
    { id: 2, kind: 'news', title: 'Infosys signs deal', url: 'https://news.example.com/1', published_at: '2026-12-20T08:00:00Z', retrieved_at: '2026-12-23T10:00:00Z' },
  ],
  quality: { sections_required: 6, sections_complete: 5, statements_to_cite: 12, statements_cited: 12, citation_coverage: 1 },
  disclaimer: 'Not investment advice.',
}

export function researchTask(status) {
  const run = (agent, extra = {}) => ({ agent, status: 'success', attempts: 1, seconds: 1.2, summary: `${agent} summary.`, error: null, ...extra })
  const done = {
    pending: [],
    running: [run('technical'), run('fundamental', { status: 'failed', summary: null, error: 'Data source unavailable' })],
    completed: [run('fundamental', { attempts: 2 }), run('technical'), run('news'), run('risk')],
    partial: [run('fundamental', { status: 'failed', attempts: 3, summary: null, error: 'Data source unavailable' }), run('technical'), run('news'), run('risk')],
  }[status]
  const names = ['fundamental', 'technical', 'news', 'risk']
  const finished = done.map((r) => r.agent)
  return {
    task_id: 7, ticker: 'INFY', market: 'NSE', requested_period: '6M', status, created_at: '2026-12-23T10:00:00Z',
    completed_at: status === 'completed' || status === 'partial' ? '2026-12-23T10:00:05Z' : null, has_report: false,
    agents: done, pending_agents: status === 'pending' || status === 'running' ? names.filter((n) => !finished.includes(n)) : [],
    trace: status === 'pending' ? null : {
      request: { ticker: 'INFY', market: 'NSE', company_name: 'Infosys Limited', period: '6M', agents: names, notes: ["'Infosys' was matched to Infosys Limited (INFY on NSE)."] },
      plan: names.map((agent) => ({ agent, purpose: `${agent} purpose`, depends_on: agent === 'risk' ? names.slice(0, 3) : [] })), runs: done, checks: [],
      conflicts: status === 'running' ? [] : ['The fundamentals look strong, but the price trend is downward.'],
      events: [{ at: '2026-12-23T10:00:01Z', node: 'review', message: 'fundamental: trying again (2 of 3).', level: 'warning' }], total_seconds: 4.2,
    },
  }
}

function riskResult(market, ticker, period) {
  const metric = (key, label, value, unit = 'percent') => ({ key, label, value, unit, formula: `${key} formula`, explanation: `${label} explained.` })
  return {
    agent: 'risk_analysis', version: '1.0', ticker, market, status: 'success', generated_at: '2026-12-11T10:00:00Z',
    period, as_of: '2026-12-10', currency: 'INR', price: 1335.7, risk_score: 43, risk_level: 'moderate',
    summary: 'Risk score 43/100 (moderate). Past risk is not a guarantee of future risk.',
    components: [
      { key: 'volatility', label: 'Volatility', shown_value: '24.3%', score: 45, weight: 0.27, explanation: 'Below 20% = 20 points.' },
      { key: 'drawdown', label: 'Maximum drawdown', shown_value: '32.1%', score: 70, weight: 0.18, explanation: 'Above 30% = 70.' },
      { key: 'beta', label: 'Market sensitivity (beta)', shown_value: '1.28', score: 70, weight: 0.13, explanation: 'beta rule' },
      { key: 'financial', label: 'Financial risk', shown_value: '0 flag(s)', score: 15, weight: 0.18, explanation: 'no flags' },
      { key: 'news', label: 'News risk', shown_value: 'neutral', score: 40, weight: 0.14, explanation: 'neutral' },
      { key: 'disagreement', label: 'Disagreement between agents', shown_value: '1 conflict(s)', score: 50, weight: 0.10, explanation: 'one' },
    ],
    metrics: [metric('volatility', 'Volatility (annualised)', 0.243), metric('var_95', 'Value at Risk, 1 day, 95%', 0.023), metric('beta', 'Beta vs NIFTY 50', 1.28, 'ratio')],
    drawdown: { max_drawdown: 0.321, peak_date: '2026-01-02', trough_date: '2026-10-27', recovery_date: null, days_peak_to_trough: 298, current_drawdown: 0.135 },
    benchmark: { symbol: '^NSEI', name: 'NIFTY 50', beta: 1.28, correlation: 0.78, days_compared: 245, stock_return: -0.125, benchmark_return: 0.05 },
    scenarios: [
      { name: 'bear', label: 'Bear case (5th percentile)', horizon_days: 63, price: 1050, change: -0.21, explanation: '1 chance in 20 of ending lower.' },
      { name: 'base', label: 'Base case (median)', horizon_days: 63, price: 1290, change: -0.03, explanation: 'Middle outcome.' },
      { name: 'bull', label: 'Bull case (95th percentile)', horizon_days: 63, price: 1580, change: 0.18, explanation: '1 chance in 20 of ending higher.' },
    ],
    risk_factors: [
      { category: 'market', severity: 'medium', title: 'Deep drawdown', detail: 'Fell 32% from its peak.', source_agent: 'risk_analysis' },
      { category: 'data', severity: 'low', title: 'No official source', detail: 'News only.', source_agent: 'news_sentiment' },
    ],
    conflicts: [{ agents: ['technical_analysis', 'fundamental_analysis'], description: 'The price trend is upward, but the fundamentals show weakening profitability.', evidence: ['net income growth was -18.0% in FY2026'] }],
    agents: [
      { agent: 'fundamental_analysis', status: 'success', stance: 'bearish', verdict: 'Fundamentals: weak' },
      { agent: 'technical_analysis', status: 'success', stance: 'bullish', verdict: 'Technical trend: upward' },
      { agent: 'news_sentiment', status: 'success', stance: 'neutral', verdict: 'News tone: neutral' },
    ],
    chart: { dates: ['2026-12-08', '2026-12-09', '2026-12-10'], close: [1300, 1320, 1335.7], drawdown: [-0.15, -0.14, -0.135], daily_returns: [0.015, 0.012] },
    findings: [], data_issues: [], limitations: ['Past risk is not a guarantee of future risk.'], sources: [SOURCE],
  }
}

function newsResult(market, ticker) {
  const base = {
    agent: 'news_sentiment', version: '1.0', ticker, market, generated_at: '2026-12-11T10:00:00Z', lookback_days: 30,
    limitations: ['Sentiment describes how the news reads, not where the share price will go.'], sources: [SOURCE],
    method: 'Rule-based finance sentiment. Accuracy on the Financial PhraseBank: 82.1%.',
  }
  if (ticker === 'QUIETCO') {
    return {
      ...base, status: 'unavailable', summary: 'News analysis is unavailable: no news about QUIETCO was found in the last 30 days. Nothing is invented to fill the gap.',
      findings: [], data_issues: [{ code: 'no_relevant_news', severity: 'warning', message: 'no news found' }],
      overall_sentiment: 'insufficient_data', average_score: null, counts: { positive: 0, neutral: 0, negative: 0 },
      articles_found: 0, articles_used: 0, articles_excluded: 0, official_filings: 0, articles: [], events: [], conflicts: [], timeline: [],
    }
  }
  const article = (title, sentiment, score, extra = {}) => ({
    title, summary: `${title} summary.`, publisher: 'Test Wire', url: `https://news.example.com/${encodeURIComponent(title)}`,
    published_at: '2026-12-10T08:00:00Z', kind: 'news', relevance: 'headline', sentiment, sentiment_score: score,
    sentiment_reasons: [], events: [], uncertain: false, uncertainty_terms: [], also_reported_by: [], ...extra,
  })
  return {
    ...base, status: 'success', overall_sentiment: 'positive', average_score: 0.31,
    summary: '3 news stories about Reliance from the last 30 days read positive overall. Sentiment describes the tone of the news, not a price forecast.',
    counts: { positive: 2, neutral: 0, negative: 1 }, articles_found: 8, articles_used: 3, articles_excluded: 5, official_filings: 1,
    articles: [
      article('Reliance profit rose 12%', 'positive', 0.5, { events: ['earnings'], sentiment_reasons: ['profit rose (+)'] }),
      article('Reliance in talks to buy a startup', 'positive', 0.3, { events: ['merger_acquisition'], uncertain: true, uncertainty_terms: ['in talks'] }),
      article('Reliance faces probe', 'negative', -0.4, { events: ['legal_regulatory'], also_reported_by: ['Other Wire'] }),
      article('8-K: Results of operations (item 2.02)', 'neutral', 0, { kind: 'official', relevance: 'official', publisher: 'SEC EDGAR', events: ['earnings'] }),
    ],
    events: [{ category: 'earnings', label: 'Earnings / results', date: '2026-12-10', title: 'Reliance profit rose 12%', url: 'https://news.example.com/a', kind: 'news', sentiment: 'positive', uncertain: false }],
    conflicts: [{ topic: 'Earnings / results', description: 'Stories about earnings / results disagree.', positive_title: 'Profit beat', positive_url: 'https://x/1', negative_title: 'Revenue missed', negative_url: 'https://x/2' }],
    timeline: [{ date: '2026-12-09', average_score: -0.4, articles: 1 }, { date: '2026-12-10', average_score: 0.4, articles: 2 }],
    findings: [{ category: 'Coverage', text: '3 relevant stories.', kind: 'calculated', signal: 'neutral' }],
    data_issues: [{ code: 'no_official_source', severity: 'info', message: 'Official NSE/BSE announcements have no permitted free API.' }],
  }
}

function technicalResult(market, ticker, period) {
  const dates = ['2026-12-01', '2026-12-02', '2026-12-03']
  const line = (a, b, c) => [a, b, c]
  return {
    agent: 'technical_analysis', version: '1.0', ticker, market, status: 'success', generated_at: '2026-12-03T10:00:00Z',
    period, as_of: '2026-12-03', currency: 'INR', price: 1335.7, verdict: 'mixed',
    period_return: -0.136, trend_slope: -0.12, trend_r2: 0.41, volatility: 0.242, period_high: 1611.8, period_low: 1152.2,
    summary: 'Of the predefined conditions, 3 are bullish and 3 bearish, which give mixed signals. These indicators describe past prices and are not a prediction.',
    indicators: [
      { key: 'rsi14', label: 'RSI 14', value: 52.7, description: "Wilder's RSI" },
      { key: 'volatility20', label: 'Volatility (20 days)', value: 0.16, description: 'Annualised' },
    ],
    conditions: [
      { key: 'price_vs_sma50', name: 'Price above 50-day average', rule: 'close > SMA(50) is bullish', triggered: true, signal: 'bullish', detail: 'Close 1,335.70 vs SMA 1,262.73 (+5.8%).' },
      { key: 'macd_vs_signal', name: 'MACD below signal line', rule: 'MACD > signal is bullish', triggered: true, signal: 'bearish', detail: 'MACD 28.7 vs signal 34.9.' },
      { key: 'rsi_level', name: 'RSI in normal range', rule: '30 <= RSI <= 70', triggered: false, signal: 'neutral', detail: 'RSI 52.7.' },
    ],
    chart: {
      dates, close: line(1340, 1350, 1335.7), sma20: line(1300, 1310, 1320), sma50: line(1260, 1261, 1262.7),
      sma200: line(1320, 1320, 1320.3), ema20: line(1330, 1335, 1339.9), ema50: line(1295, 1298, 1300),
      rsi14: line(55, 58, 52.7), macd: line(35, 32, 28.7), macd_signal: line(33, 34, 34.9),
      macd_histogram: line(2, -2, -6.2), volatility20: line(0.15, 0.16, 0.16),
    },
    findings: [{ category: 'Trend', text: 'The price changed by -13.6% over 1Y.', kind: 'calculated', signal: 'negative' }],
    data_issues: [],
    limitations: ['Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.'],
    sources: [SOURCE],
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
    research: [], // finished research tasks shown in the history
    hasReport: false,
    stages: ['completed'], // what GET /research/{id} answers, one after the other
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
    if (path === '/research/history') return json(200, { items: state.research, total: state.research.length, limit: 20, offset: 0 })

    // ---- Module 7: research tasks ----
    if (path === '/research' && method === 'POST') {
      const request = JSON.parse(body)
      state.requests.push({ kind: 'research', ...request })
      if (request.query === 'nonsense') return json(422, { detail: "No listed company matches 'nonsense'" })
      return json(202, researchTask('pending'))
    }
    if (/^\/research\/\d+$/.test(path)) {
      if (path === '/research/404') return json(404, { detail: 'Research task not found' })
      if (method === 'DELETE') { state.deleted = path; return json(204, null) }
      // each request sees the next stage; the last one stays
      const task = researchTask(state.stages.length > 1 ? state.stages.shift() : state.stages[0])
      return json(200, { ...task, has_report: state.hasReport && task.completed_at !== null })
    }

    // ---- Module 8: reports ----
    if (path === '/research/7/report') return json(200, REPORT)
    const file = path.match(/^\/research\/7\/report\.(md|pdf)$/)
    if (file) {
      if (state.downloadFails) return json(404, { detail: 'This task has no report' })
      return Promise.resolve(new Response('file content', {
        status: 200, headers: { 'Content-Disposition': `attachment; filename="INFY_NSE_2026-12-23_research.${file[1]}"` },
      }))
    }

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
    // ---- Module 3: fundamental analysis agent ----
    const fundamental = path.match(/^\/agents\/fundamental\/([A-Z]+)\/([^/]+)$/)
    if (fundamental) return json(200, fundamentalResult(fundamental[1], fundamental[2]))

    // ---- Module 6: risk agent ----
    const risk = path.match(/^\/agents\/risk\/([A-Z]+)\/([^/]+)$/)
    if (risk) {
      const period = new URL(url).searchParams.get('period')
      state.requests.push({ kind: 'risk', market: risk[1], ticker: risk[2], period })
      return json(200, riskResult(risk[1], risk[2], period))
    }

    // ---- Module 5: news and sentiment agent ----
    const news = path.match(/^\/agents\/news\/([A-Z]+)\/([^/]+)$/)
    if (news) return json(200, newsResult(news[1], news[2]))

    // ---- Module 4: technical analysis agent ----
    const technical = path.match(/^\/agents\/technical\/([A-Z]+)\/([^/]+)$/)
    if (technical) {
      const period = new URL(url).searchParams.get('period')
      state.requests.push({ kind: 'technical', market: technical[1], ticker: technical[2], period })
      return json(200, technicalResult(technical[1], technical[2], period))
    }
    return json(404, { detail: 'Not Found' })
  })

  vi.spyOn(globalThis, 'fetch').mockImplementation(fetchMock)
  return { state, fetchMock }
}

export function storeValidSession() {
  localStorage.setItem('sra.session', JSON.stringify({ token: 'valid-token', expiresAt: Date.now() + 3_600_000 }))
}
