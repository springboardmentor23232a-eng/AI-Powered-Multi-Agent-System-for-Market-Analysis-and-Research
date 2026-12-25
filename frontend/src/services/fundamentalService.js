import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 3: Fundamental Analysis. Uses the shared axios instance, so the JWT is attached automatically.
export const fundamentalService = {
  report: (symbol, market) => d(api.get(`/api/fundamentals/${encodeURIComponent(symbol)}`, { params: { market } })),
  peers: (symbol, market, peers) =>
    d(api.get(`/api/fundamentals/${encodeURIComponent(symbol)}/peers`, { params: { market, peers: peers || undefined } })),
  kaggleCompanies: (q) => d(api.get("/api/fundamentals/kaggle/companies", { params: { q } })),
  kaggleReport: (company) => d(api.get(`/api/fundamentals/kaggle/${encodeURIComponent(company)}`)),
  recent: () => d(api.get("/api/fundamentals/recent")),
};
