import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 4: Technical Analysis (JWT is attached by the shared axios instance).
export const technicalService = {
  report: (symbol, market, period) => d(api.get(`/api/technical/${encodeURIComponent(symbol)}`, { params: { market, period } })),
  ml: (symbol, market) => d(api.get(`/api/technical/${encodeURIComponent(symbol)}/ml`, { params: { market }, timeout: 120000 })),
  recent: () => d(api.get("/api/technical/recent")),
};
