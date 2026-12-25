import api from "./api.js";

const d = (p) => p.then((r) => r.data);

// Module 5: News & Sentiment (JWT is attached by the shared axios instance). Fetching three sources can take a while.
export const newsService = {
  report: (symbol, market, days) => d(api.get(`/api/news/${encodeURIComponent(symbol)}`, { params: { market, days }, timeout: 120000 })),
  recent: () => d(api.get("/api/news/recent")),
};
