// Small wrapper around fetch() that talks to the FastAPI backend.
// Every function returns parsed JSON or throws an ApiError with a readable message.

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// FastAPI returns errors as {detail: "text"} or, for validation errors,
// {detail: [{loc: [...], msg: "..."}]}. Turn either shape into one sentence.
function errorMessageFrom(body, status) {
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        const field = item.loc?.filter((part) => part !== 'body').join('.')
        const msg = (item.msg ?? 'Invalid value').replace(/^Value error, /, '')
        return field ? `${field}: ${msg}` : msg
      })
      .join('; ')
  }
  return `Request failed (HTTP ${status})`
}

async function request(path, { method = 'GET', token, json, form, file = false } = {}) {
  const headers = {}
  let body
  if (token) headers.Authorization = `Bearer ${token}`
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (form !== undefined) {
    body = new URLSearchParams(form)
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { method, headers, body })
  } catch {
    throw new ApiError('Cannot reach the server. Is the backend running?', 0)
  }

  if (response.status === 204) return null
  if (file && response.ok) {
    const filename = response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]
    return { blob: await response.blob(), filename }
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(errorMessageFrom(data, response.status), response.status)
  return data
}

export const api = {
  register: (email, password) =>
    request('/auth/register', { method: 'POST', json: { email, password } }),
  // OAuth2 password flow: the email goes in the "username" form field.
  login: (email, password) =>
    request('/auth/login', { method: 'POST', form: { username: email, password } }),
  me: (token) => request('/auth/me', { token }),

  getPreferences: (token) => request('/users/me/preferences', { token }),
  updatePreferences: (token, changes) =>
    request('/users/me/preferences', { method: 'PUT', token, json: changes }),

  getWatchlist: (token) => request('/watchlist', { token }),
  addToWatchlist: (token, ticker, market) =>
    request('/watchlist', { method: 'POST', token, json: { ticker, market } }),
  removeFromWatchlist: (token, savedStockId) =>
    request(`/watchlist/${savedStockId}`, { method: 'DELETE', token }),

  getResearchHistory: (token, { limit = 20, offset = 0 } = {}) =>
    request(`/research/history?limit=${limit}&offset=${offset}`, { token }),

  // Module 2: stock search and market data
  searchStocks: (token, query, market) => {
    const params = new URLSearchParams({ q: query })
    if (market) params.set('market', market)
    return request(`/stocks/search?${params}`, { token })
  },
  getPriceHistory: (token, market, ticker, period = '1Y') =>
    request(`/stocks/${market}/${encodeURIComponent(ticker)}/history?period=${period}`, { token }),
  getProfile: (token, market, ticker) =>
    request(`/stocks/${market}/${encodeURIComponent(ticker)}/profile`, { token }),
  getFinancials: (token, market, ticker) =>
    request(`/stocks/${market}/${encodeURIComponent(ticker)}/financials`, { token }),

  // Module 3: analysis agents
  getFundamentalAnalysis: (token, market, ticker) =>
    request(`/agents/fundamental/${market}/${encodeURIComponent(ticker)}`, { token }),
  getTechnicalAnalysis: (token, market, ticker, period = '1Y') =>
    request(`/agents/technical/${market}/${encodeURIComponent(ticker)}?period=${period}`, { token }),
  getNewsAnalysis: (token, market, ticker) =>
    request(`/agents/news/${market}/${encodeURIComponent(ticker)}`, { token }),
  getRiskAnalysis: (token, market, ticker, period = '1Y') =>
    request(`/agents/risk/${market}/${encodeURIComponent(ticker)}?period=${period}`, { token }),

  // Module 7: full research runs (body: { query } or { ticker, market, period, agents })
  startResearch: (token, body) => request('/research', { method: 'POST', token, json: body }),
  getResearchTask: (token, taskId) => request(`/research/${taskId}`, { token }),
  deleteResearch: (token, taskId) => request(`/research/${taskId}`, { method: 'DELETE', token }),

  // Module 8: research reports (format: 'md' or 'pdf')
  getReport: (token, taskId) => request(`/research/${taskId}/report`, { token }),
  downloadReport: (token, taskId, format) => request(`/research/${taskId}/report.${format}`, { token, file: true }),
}
