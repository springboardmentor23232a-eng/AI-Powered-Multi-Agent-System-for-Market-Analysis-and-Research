// Suggested peers for the Fundamental card. A stock is compared with the other members of its group.
const GROUPS = [
  ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA"],          // US big tech
  ["NVDA", "AMD", "INTC", "AVGO", "QCOM", "TSM"],             // US chips
  ["TSLA", "GM", "F", "TM"],                                  // autos (US)
  ["JPM", "BAC", "WFC", "C", "GS"],                           // US banks
  ["TCS", "INFY", "WIPRO", "HCLTECH", "TECHM"],               // Indian IT
  ["HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK"], // Indian banks
  ["RELIANCE", "ONGC", "IOC", "BPCL"],                        // Indian energy
  ["TATAMOTORS", "MARUTI", "M&M", "BAJAJ-AUTO"],              // Indian autos
];

// company names people type -> ticker
const NAMES = {
  apple: "AAPL", microsoft: "MSFT", google: "GOOGL", alphabet: "GOOGL", amazon: "AMZN", meta: "META",
  facebook: "META", nvidia: "NVDA", tesla: "TSLA", amd: "AMD", intel: "INTC", netflix: "NFLX",
  tcs: "TCS", infosys: "INFY", wipro: "WIPRO", hcl: "HCLTECH", "tech mahindra": "TECHM",
  reliance: "RELIANCE", "hdfc bank": "HDFCBANK", hdfc: "HDFCBANK", icici: "ICICIBANK", sbi: "SBIN",
};

export const MAX_PEERS = 4;
const base = (t) => String(t || "").trim().toUpperCase().replace(/\.(NS|BO)$/, "");

export function suggestPeers(ticker) {
  const me = base(ticker);
  const group = GROUPS.find((g) => g.includes(me));
  return group ? group.filter((t) => t !== me) : [];
}

// "google, Microsoft , infy" -> ["GOOGL", "MSFT", "INFY"] (no duplicates, no own ticker, max 4)
export function parsePeers(text, ownTicker = "") {
  const out = [];
  for (const raw of String(text || "").split(",")) {
    const key = raw.trim().toLowerCase().replace(/\s+/g, " ");
    if (!key) continue;
    const t = NAMES[key] || base(raw);
    if (t && t !== base(ownTicker) && !out.includes(t)) out.push(t);
  }
  return out.slice(0, MAX_PEERS);
}
