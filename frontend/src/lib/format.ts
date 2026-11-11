export const pct = (x: number | null | undefined, digits = 1): string =>
  x === null || x === undefined ? "n/a" : `${(x * 100).toFixed(digits)}%`;

export const num = (x: number | null | undefined, digits = 2): string =>
  x === null || x === undefined ? "n/a" : x.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const formatPeerMetric = (metric: string, value: number): string =>
  metric === "net_margin" || metric === "roe" ? pct(value) : num(value);

export const fiscalYearRange = (startYear: number | null | undefined, endYear: number | null | undefined): string =>
  startYear == null || endYear == null ? "Unavailable" : `FY${startYear} to FY${endYear}`;

export const shortDate = (iso: string | null | undefined): string => (iso ? iso.slice(0, 10) : "undated");

export const currency = (x: number | null | undefined): string =>
  x == null ? "—" : `₹${x.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const formatChange = (change: number | null | undefined, pct: number | null | undefined): string => {
  if (change == null) return "—";
  const sign = change > 0 ? "+" : "";
  const pctStr = pct != null ? ` (${sign}${pct.toFixed(2)}%)` : "";
  return `${sign}₹${Math.abs(change).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${pctStr}`;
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
