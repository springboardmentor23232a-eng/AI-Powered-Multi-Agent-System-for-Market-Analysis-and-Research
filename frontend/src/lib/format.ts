export const pct = (x: number | null | undefined, digits = 1): string =>
  x === null || x === undefined ? "n/a" : `${(x * 100).toFixed(digits)}%`;

export const num = (x: number | null | undefined, digits = 2): string =>
  x === null || x === undefined ? "n/a" : x.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const formatPeerMetric = (metric: string, value: number): string =>
  ["net_margin", "gross_margin", "operating_margin", "roe", "roa"].includes(metric) ? pct(value) : num(value);

export const fiscalYearRange = (startYear: number | null | undefined, endYear: number | null | undefined): string =>
  startYear == null || endYear == null ? "Unavailable" : `FY${startYear} to FY${endYear}`;

export const shortDate = (iso: string | null | undefined): string => (iso ? iso.slice(0, 10) : "undated");

export const isUsdMarket = (market?: string | null): boolean =>
  market === "NASDAQ" || market === "NYSE";

export const currencySymbol = (market?: string | null): string =>
  isUsdMarket(market) ? "$" : "₹";

export const currency = (x: number | null | undefined, market?: string | null): string => {
  if (x == null) return "—";
  const sym = currencySymbol(market);
  const locale = isUsdMarket(market) ? "en-US" : "en-IN";
  return `${sym}${x.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

export const formatChange = (change: number | null | undefined, pct: number | null | undefined, market?: string | null): string => {
  if (change == null) return "—";
  const sign = change > 0 ? "+" : "";
  const sym = currencySymbol(market);
  const locale = isUsdMarket(market) ? "en-US" : "en-IN";
  const pctStr = pct != null ? ` (${sign}${pct.toFixed(2)}%)` : "";
  return `${sign}${sym}${Math.abs(change).toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${pctStr}`;
};

export const isTerminal = (status: string): boolean => !["queued", "running"].includes(status);

export const formatTaskStatus = (status: string | null | undefined): string => {
  if (!status) return "Unknown";
  switch (status.toLowerCase()) {
    case "queued":
      return "Pending";
    case "running":
      return "Processing";
    case "completed":
      return "Completed";
    case "failed":
      return "Failed";
    case "partial":
      return "Partial";
    case "success":
      return "Completed";
    default:
      return status.charAt(0).toUpperCase() + status.slice(1);
  }
};
