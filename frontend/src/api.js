const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";
let memoryCsrfToken = "";
let csrfRefresh = null;

function getCookie(name) {
  const row = document.cookie
    .split("; ")
    .find((item) => item.startsWith(`${name}=`));

  return row ? decodeURIComponent(row.substring(name.length + 1)) : "";
}

async function refreshCsrfToken() {
  if (!csrfRefresh) {
    csrfRefresh = fetch(`${API_URL}/api/auth/me`, { credentials: "include", cache: "no-store" })
      .then((response) => {
        if (!response.ok) return "";
        memoryCsrfToken = response.headers.get("X-CSRF-Token") || getCookie("csrf_token");
        return memoryCsrfToken;
      })
      .finally(() => { csrfRefresh = null; });
  }
  return csrfRefresh;
}

async function request(path, { notifySessionExpired = true, ...options } = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };
  const mutating = ["POST", "PUT", "PATCH", "DELETE"].includes(method);
  const requiresSession = mutating && !["/api/auth/login", "/api/auth/register"].includes(path);

  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  if (mutating) {
    let csrf = memoryCsrfToken || getCookie("csrf_token");
    if (!csrf && requiresSession) csrf = await refreshCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  const send = () => fetch(`${API_URL}${path}`, {
    ...options, method, headers, credentials: "include"
  });
  let response = await send();
  // A CSRF rejection occurs before the protected action, so it is safe to retry once.
  if (requiresSession && response.status === 403) {
    const failure = await response.clone().json().catch(() => ({}));
    if (failure.detail === "CSRF validation failed.") {
      memoryCsrfToken = "";
      const csrf = await refreshCsrfToken();
      if (csrf) {
        headers["X-CSRF-Token"] = csrf;
        response = await send();
      }
    }
  }

  const nextCsrf = response.headers.get("X-CSRF-Token");
  if (nextCsrf) memoryCsrfToken = nextCsrf;
  if ((path === "/api/auth/logout" && response.ok) || response.status === 401) memoryCsrfToken = "";

  if (options.download && response.ok) return response.blob();
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    if (response.status === 401 && notifySessionExpired) {
      window.dispatchEvent(new Event("session-expired"));
    }
    const error = new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }

  return data;
}

function exportPath(taskId, format, sections) {
  const params = new URLSearchParams();
  for (const section of sections || []) params.append("sections", section);
  return `/api/research-tasks/${taskId}/${format}?${params}`;
}

export const api = {
  register: (body) =>
    request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(body)
    }),

  login: (body) =>
    request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(body)
    }),

  me: (options) => request("/api/auth/me", options),
  logout: () =>
    request("/api/auth/logout", {
      method: "POST",
      body: JSON.stringify({})
    }),

  getWatchlist: () => request("/api/watchlist"),
  searchStocks: (query, market) =>
    request(`/api/stocks/search?q=${encodeURIComponent(query)}&market=${encodeURIComponent(market)}`),
  addStock: (stock) =>
    request("/api/watchlist", {
      method: "POST",
      body: JSON.stringify(stock)
    }),
  removeStock: (id) =>
    request(`/api/watchlist/${id}`, { method: "DELETE" }),

  getPreferences: () => request("/api/preferences"),
  savePreferences: (preferences) =>
    request("/api/preferences", {
      method: "PUT",
      body: JSON.stringify(preferences)
    }),

  getTasks: () => request("/api/research-tasks"),
  createTask: (task) =>
    request("/api/research-tasks", {
      method: "POST",
      body: JSON.stringify(task)
    }),
  getLatestResearchWorkflow: (signal) => request("/api/research-workflows/latest", { signal }),

  getResearchWorkflow: (taskId, signal) =>
    request(`/api/research-tasks/${taskId}/workflow`, { signal }),

  getReport: (taskId) =>
    request(`/api/research-tasks/${taskId}/report`),

  generateReport: (taskId) => request(`/api/research-tasks/${taskId}/report`, { method: "POST" }),

  getDatasetCompanies: (signal) => request("/api/market/catalog", { signal }),
  getFundamentals: (ticker, filters, signal) => request(
    `/api/market/fundamentals/${encodeURIComponent(ticker)}?${new URLSearchParams(filters)}`,
    { signal }
  ),

  getNewsSentiment: (ticker, market, signal) => request(
    `/api/market/news/${encodeURIComponent(ticker)}?${new URLSearchParams({ market, include_official: false })}`, { signal }
  ),
  getOfficialDisclosures: (ticker, market, signal) => request(
    `/api/market/disclosures/${encodeURIComponent(ticker)}?${new URLSearchParams({ market })}`, { signal }
  ),
  getCompanyRisk: (ticker, market, signal) => request(
    `/api/market/risk/${encodeURIComponent(ticker)}?${new URLSearchParams({ market })}`, { signal }
  ),
  getTechnical: (ticker, market, signal) => request(
    `/api/market/technical/${encodeURIComponent(ticker)}?market=${encodeURIComponent(market || "ALL")}`, { signal }
  ),
  getPrices: (ticker, filters, signal) => request(
    `/api/market/prices/${encodeURIComponent(ticker)}?${new URLSearchParams(filters)}`, { signal }
  ),
  getModelMetrics: () => request("/api/market/model-metrics"),
  getTechnicalModelMetrics: () => request("/api/market/technical-model-metrics"),
  getSources: () => request("/api/sources"),
  getPortfolio: () => request("/api/paper"),
  placePaperOrder: (order) => request("/api/paper/orders", { method: "POST", body: JSON.stringify(order) }),
  downloadMarkdown: (taskId, sections) => request(exportPath(taskId, "markdown", sections), { download: true }),
  downloadReport: (taskId, sections) => request(exportPath(taskId, "pdf", sections), { download: true }),
  downloadReportJson: (taskId, sections) => request(exportPath(taskId, "json", sections), { download: true }),

  searchMarket: (query, market = "ALL", signal, preferCatalogExact = false) => {
    const filters = new URLSearchParams({ q: query, market });
    if (preferCatalogExact) filters.set("prefer_catalog_exact", "true");
    return request(`/api/market/search?${filters}`, { signal });
  },
  getHistoricalData: (ticker, market = "NSE", period = "1y", interval = "1d") =>
    request(
      `/api/market/historical/${encodeURIComponent(ticker)}?market=${encodeURIComponent(market)}&period=${encodeURIComponent(period)}&interval=${encodeURIComponent(interval)}`
    ),
  getCompanyProfile: (ticker, market = "NSE") =>
    request(`/api/market/profile/${encodeURIComponent(ticker)}?market=${encodeURIComponent(market)}`),
  getFinancialStatements: (ticker, market = "NSE") =>
    request(`/api/market/financials/${encodeURIComponent(ticker)}?market=${encodeURIComponent(market)}`),
  collectMarketData: (payload) =>
    request("/api/market/collect", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRecordedMarketData: () => request("/api/market/records"),
  getRecordedMarketDataDetail: (recordId) =>
    request(`/api/market/records/${recordId}`),
  deleteRecordedMarketData: (recordId) =>
    request(`/api/market/records/${recordId}`, { method: "DELETE" }),
  getMarketApiConfig: () => request("/api/market/config"),

  googleLoginUrl: `${API_URL}/api/auth/google/login`
};
