/**
 * Centralized Axios API client for the FastAPI backend.
 * Automatically attaches the JWT Bearer token from localStorage to requests.
 */
import axios from "axios";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

// Attach JWT token to every outgoing request if logged in
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("auth_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

function triggerBlobDownload(blobData, filename) {
  const url = URL.createObjectURL(blobData);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const authApi = {
  register: (payload) => apiClient.post("/api/auth/register", payload),
  login: (payload) => apiClient.post("/api/auth/login", payload),
  me: () => apiClient.get("/api/auth/me"),
  updatePreferences: (payload) =>
    apiClient.put("/api/auth/preferences", payload),
};

export const stocksApi = {
  search: (q, market = "ALL", limit = 10) =>
    apiClient.get("/api/stocks/search", { params: { q, market, limit } }),
  quote: (ticker) => apiClient.get(`/api/stocks/${encodeURIComponent(ticker)}/quote`),
  history: (ticker, period = "1y", interval = "1d") =>
    apiClient.get(`/api/stocks/${encodeURIComponent(ticker)}/history`, {
      params: { period, interval },
    }),
  financials: (ticker) =>
    apiClient.get(`/api/stocks/${encodeURIComponent(ticker)}/financials`),
};

export const watchlistApi = {
  list: () => apiClient.get("/api/watchlist"),
  add: (payload) => apiClient.post("/api/watchlist", payload),
  remove: (ticker) =>
    apiClient.delete(`/api/watchlist/${encodeURIComponent(ticker)}`),
};

export const watchlistsApi = {
  list: () => apiClient.get("/api/watchlists"),
  create: (payload) => apiClient.post("/api/watchlists", payload),
  addStock: (watchlistId, payload) =>
    apiClient.post(`/api/watchlists/${watchlistId}/stocks`, payload),
  removeStock: (watchlistId, symbol) =>
    apiClient.delete(
      `/api/watchlists/${watchlistId}/stocks/${encodeURIComponent(symbol)}`
    ),
  remove: (watchlistId) => apiClient.delete(`/api/watchlists/${watchlistId}`),
};

export const agentsApi = {
  runFundamental: (ticker, peers = []) =>
    apiClient.post("/api/agents/fundamental", { ticker, peers }),
  runTechnical: (ticker, period = "1y", interval = "1d") =>
    apiClient.post("/api/agents/technical", { ticker, period, interval }),
  runNewsSentiment: (ticker, max_articles = 10) =>
    apiClient.post("/api/agents/news-sentiment", { ticker, max_articles }),
  runRisk: (ticker, period = "1y") =>
    apiClient.post("/api/agents/risk", { ticker, period }),
};

export const researchApi = {
  start: (ticker, period = "1y", peers = [], options = {}) =>
    apiClient.post("/api/research/start", {
      ticker,
      period,
      peers,
      ...options,
    }),
  analyze: (ticker, period = "1y", peers = [], options = {}) =>
    apiClient.post("/api/research/analyze", {
      ticker,
      period,
      peers,
      ...options,
    }),
  streamUrl: (taskId) => {
    const token = localStorage.getItem("auth_token") || "";
    return `${API_BASE_URL}/api/research/${taskId}/stream?token=${encodeURIComponent(
      token
    )}`;
  },
  history: (params = {}) => apiClient.get("/api/research/history", { params }),
  compare: (taskA, taskB) =>
    apiClient.get("/api/research/compare", {
      params: { task_a: taskA, task_b: taskB },
    }),
  detail: (taskId) => apiClient.get(`/api/research/${taskId}`),
  agents: (taskId) => apiClient.get(`/api/research/${taskId}/agents`),
  report: (taskId) => apiClient.get(`/api/research/${taskId}/report`),
  downloadPdf: async (taskId, ticker = "report") => {
    const res = await apiClient.get(`/api/research/${taskId}/export/pdf`, {
      responseType: "blob",
    });
    triggerBlobDownload(res.data, `${ticker}_${taskId}_research_report.pdf`);
  },
  downloadMarkdown: async (taskId, ticker = "report") => {
    const res = await apiClient.get(`/api/research/${taskId}/export/markdown`, {
      responseType: "blob",
    });
    triggerBlobDownload(res.data, `${ticker}_${taskId}_research_report.md`);
  },
  remove: (taskId) => apiClient.delete(`/api/research/${taskId}`),
};

export default apiClient;
