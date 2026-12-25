import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 6: Risk Analysis (JWT is attached by the shared axios instance). Price history may need a live fetch, so allow time.
export const riskService = {
  report: (symbol, market) => d(api.get(`/api/risk/${encodeURIComponent(symbol)}`, { params: { market }, timeout: 120000 })),
};
