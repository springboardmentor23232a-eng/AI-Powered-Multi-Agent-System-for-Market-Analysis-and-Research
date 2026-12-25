import api from "./api.js";

const d = (p) => p.then((r) => r.data);

export const authService = {
  login: (email, password) =>
    d(api.post("/api/auth/login", new URLSearchParams({ username: email, password }),
      { headers: { "Content-Type": "application/x-www-form-urlencoded" } })),
  register: (payload) => d(api.post("/api/auth/register", payload)),
  me: () => d(api.get("/api/auth/me")),
};

export const preferenceService = {
  get: () => d(api.get("/api/preferences")),
  save: (payload) => d(api.put("/api/preferences", payload)),
};

export const watchlistService = {
  list: () => d(api.get("/api/watchlist")),
  add: (payload) => d(api.post("/api/watchlist", payload)),
  remove: (id) => d(api.delete(`/api/watchlist/${id}`)),
};

export const researchService = {
  history: () => d(api.get("/api/research/history")),
  create: (payload) => d(api.post("/api/research", payload)),
  report: (id) => d(api.get(`/api/research/${id}/report`)),
};

export const stockService = {
  search: (q, market) => d(api.get("/api/stocks/search", { params: { q, market: market || undefined } })),
  history: (symbol, market, period) =>
    d(api.get(`/api/stocks/${encodeURIComponent(symbol)}/history`, { params: { market, period } })),
  profile: (symbol) => d(api.get(`/api/stocks/${encodeURIComponent(symbol)}/profile`)),
  financials: (symbol) => d(api.get(`/api/stocks/${encodeURIComponent(symbol)}/financials`)),
};

export const marketService = {
  audit: (limit = 50) => d(api.get("/api/market-data/audit", { params: { limit } })),
};
