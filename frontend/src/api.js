// Small fetch wrapper. The JWT lives in an HTTP-only cookie the browser sends
// automatically; for requests that change data we echo the CSRF cookie in a header.

const BASE = import.meta.env.VITE_API_URL || ''

function getCookie(name) {
  const match = document.cookie.split('; ').find((c) => c.startsWith(`${name}=`))
  return match ? decodeURIComponent(match.split('=')[1]) : null
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

function errorMessage(body, status) {
  if (!body) return `Request failed (${status})`
  if (typeof body.detail === 'string') return body.detail
  if (Array.isArray(body.detail)) {
    // FastAPI/Pydantic validation errors
    return body.detail.map((d) => d.msg?.replace(/^Value error, /, '') || 'Invalid input').join('. ')
  }
  return `Request failed (${status})`
}

let onUnauthorized = () => {}
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn
}

export async function api(path, { method = 'GET', body, raw = false } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = getCookie('csrf_token')
    if (csrf) headers['X-CSRF-Token'] = csrf
  }
  const res = await fetch(BASE + path, {
    method,
    headers,
    credentials: 'include',
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401 && !path.startsWith('/api/auth/login')) onUnauthorized()
  if (!res.ok) {
    let data = null
    try {
      data = await res.json()
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, errorMessage(data, res.status))
  }
  if (raw) return res
  if (res.status === 204) return null
  return res.json()
}

export const Auth = {
  register: (data) => api('/api/auth/register', { method: 'POST', body: data }),
  login: (data) => api('/api/auth/login', { method: 'POST', body: data }),
  logout: () => api('/api/auth/logout', { method: 'POST' }),
  me: () => api('/api/auth/me'),
}

export const Preferences = {
  get: () => api('/api/preferences'),
  options: () => api('/api/preferences/options'),
  update: (data) => api('/api/preferences', { method: 'PUT', body: data }),
}

export const Watchlist = {
  list: () => api('/api/watchlist'),
  add: (data) => api('/api/watchlist', { method: 'POST', body: data }),
  remove: (id) => api(`/api/watchlist/${id}`, { method: 'DELETE' }),
  sectors: () => api('/api/watchlist/sectors'),
}

export const Market = {
  indices: () => api('/api/market/indices'),
  // tickers: ['TCS', 'INFY'] or ['AAPL:NASDAQ', ...]; the stock of interest first
  correlation: (tickers, market, period = '1Y') => api(`/api/market/correlation?${new URLSearchParams({ tickers: tickers.join(','), market, period })}`),
  search: (q, market) => api(`/api/market/search?${new URLSearchParams({ q, ...(market ? { market } : {}) })}`),
  prices: (ticker, market, period) =>
    api(`/api/market/${encodeURIComponent(ticker)}/prices?${new URLSearchParams({ market, period })}`),
  profile: (ticker, market) => api(`/api/market/${encodeURIComponent(ticker)}/profile?market=${market}`),
  compare: (tickers, market, period) =>
    api(`/api/market/compare?${new URLSearchParams({ tickers: tickers.join(','), market, period })}`),
  similar: (ticker, market, period) =>
    api(`/api/market/${encodeURIComponent(ticker)}/similar?${new URLSearchParams({ market, period })}`),
  technicals: (ticker, market, period) =>
    api(`/api/market/${encodeURIComponent(ticker)}/technicals?${new URLSearchParams({ market, period })}`),
  news: (ticker, market, limit = 20) =>
    api(`/api/market/${encodeURIComponent(ticker)}/news?${new URLSearchParams({ market, limit })}`),
  risk: (ticker, market, period = '1Y') =>
    api(`/api/market/${encodeURIComponent(ticker)}/risk?${new URLSearchParams({ market, period })}`).catch((e) => {
      // FastAPI's bare "Not Found" means the route does not exist: the backend is running old code
      if (e instanceof ApiError && e.status === 404 && e.message === 'Not Found') {
        throw new ApiError(404, 'Risk service not reachable. Restart the backend (an old version may still be running)')
      }
      throw e
    }),
}

// After a task is created (or rerun, or a step retried), start running it. With RUN_MODE=request (Vercel) the server does
// not run tasks after the response, so the browser asks it to: POST .../execute runs the Supervisor inside that request and
// answers when the task has finished. It is not awaited: the page navigates at once and polls /steps, so the agent map and
// the timeline still move live. Locally (RUN_MODE=background) this does nothing.
const kick = (id) => {
  Execution.start(id)
}

export const Research = {
  start: (data) => api('/api/research', { method: 'POST', body: data }).then((t) => (kick(t.task_id), t)),
  parse: (data) => api('/api/research/parse', { method: 'POST', body: data }),
  steps: (id) => api(`/api/research/${id}/steps`),
  retryStep: (id, step) => api(`/api/research/${id}/steps/${step}/retry`, { method: 'POST' }).then((r) => (kick(id), r)),
  execute: (id) => api(`/api/research/${id}/execute`, { method: 'POST' }),
  capabilities: () => api('/api/research/capabilities'),
  list: () => api('/api/research'),
  stats: (limit = 5) => api(`/api/research/stats?limit=${limit}`),
  get: (id) => api(`/api/research/${id}`),
  remove: (id) => api(`/api/research/${id}`, { method: 'DELETE' }),
  history: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null))
    return api(`/api/research/history${q.toString() ? `?${q}` : ''}`)
  },
  rerun: (id) => api(`/api/research/${id}/rerun`, { method: 'POST' }).then((t) => (kick(t.task_id), t)),
  // ext: pdf | md | xlsx. The server names the file StockIT_<TICKER>_<YYYY-MM-DD>_report.<ext>
  download: async (id, ext = 'pdf', variant) => {
    const res = await api(`/api/research/${id}/report.${ext}${variant ? `?variant=${variant}` : ''}`, { raw: true })
    const blob = await res.blob()
    const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')?.[1] || `StockIT_report_${id}.${ext}`
    const url = URL.createObjectURL(blob)
    const a = Object.assign(document.createElement('a'), { href: url, download: name })
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  },
  downloadExcel: (id) => Research.download(id, 'xlsx'),
  downloadReport: (id) => Research.download(id, 'pdf'),
  downloadMarkdown: (id) => Research.download(id, 'md'),
}

export const Sources = {
  list: (type) => api(`/api/sources${type ? `?${new URLSearchParams({ type })}` : ''}`),
}

export const Evaluation = {
  summary: () => api('/api/evaluation/summary'),
  task: (id) => api(`/api/evaluation/tasks/${id}`),
  calculations: () => api('/api/evaluation/calculations'),
  checkLinks: (taskId) => api('/api/evaluation/links/check', { method: 'POST', body: taskId ? { task_id: taskId } : {} }),
}

export const History = {
  searches: (limit = 10) => api(`/api/history/searches?limit=${limit}`),
  recordSearch: (data) => api('/api/history/searches', { method: 'POST', body: data }),
  clearSearches: () => api('/api/history/searches', { method: 'DELETE' }),
  comparisons: (limit = 10) => api(`/api/history/comparisons?limit=${limit}`),
  recordComparison: (data) => api('/api/history/comparisons', { method: 'POST', body: data }),
  deleteComparison: (id) => api(`/api/history/comparisons/${id}`, { method: 'DELETE' }),
}

// The execute requests this tab has sent: task id -> { state: 'running' | 'done' | 'failed' | 'busy', error }.
// 'busy' = the server said another request is already running the task (409).
const runs = new Map()
const listeners = new Set()
let modePromise = null

function setRun(id, value) {
  if (value) runs.set(String(id), value)
  else runs.delete(String(id))
  listeners.forEach((fn) => fn())
}

export const Execution = {
  // 'request' | 'background', from the server (cached; asked again after a failure)
  mode() {
    if (!modePromise) {
      modePromise = Research.capabilities()
        .then((c) => c.run_mode || 'background')
        .catch((e) => {
          modePromise = null
          throw e
        })
    }
    return modePromise
  },
  get: (id) => runs.get(String(id)) || null,
  subscribe(fn) {
    listeners.add(fn)
    return () => {
      listeners.delete(fn)
    }
  },
  // force: run even if the mode is unknown or background (the "Run again" button)
  async start(id, { force = false } = {}) {
    if (runs.get(String(id))?.state === 'running') return null
    setRun(id, { state: 'running' }) // at once, so the research page never sees an idle Pending task in between
    if (!force) {
      let mode = 'background'
      try {
        mode = await Execution.mode()
      } catch {
        /* unknown: leave the task Pending; the research page offers "Run again" */
      }
      if (mode !== 'request') {
        setRun(id, null)
        return null
      }
    }
    try {
      const task = await Research.execute(id)
      setRun(id, { state: 'done', status: task.status })
      return task
    } catch (e) {
      setRun(id, e.status === 409 ? { state: 'busy', error: e.message } : { state: 'failed', error: e.message })
      return null
    }
  },
}
