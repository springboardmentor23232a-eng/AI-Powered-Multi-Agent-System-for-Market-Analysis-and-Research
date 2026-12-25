export const MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"];
export const PERIODS = [
  { value: "1mo", label: "1 Month" },
  { value: "3mo", label: "3 Months" },
  { value: "6mo", label: "6 Months" },
  { value: "1y", label: "1 Year" },
  { value: "5y", label: "5 Years" },
];
export const periodLabel = (v) => PERIODS.find((p) => p.value === v)?.label || v;
export const CURRENCY = { NSE: "INR", BSE: "INR", NASDAQ: "USD", NYSE: "USD" };
