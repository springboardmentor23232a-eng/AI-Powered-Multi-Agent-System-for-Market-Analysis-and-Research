import { fmtCompact, fmtNumber } from "./format.js";

export const NA = "N/A";
export const fmtRatio = (v, unit) => (v === null || v === undefined ? NA : unit === "%" ? `${fmtNumber(v, 1)}%` : `${fmtNumber(v, 2)}x`);
export const fmtPct = (v) => (v === null || v === undefined ? NA : `${v > 0 ? "+" : ""}${fmtNumber(v, 1)}%`);
export const fmtMoney = (v) => (v === null || v === undefined ? NA : fmtCompact(v));
export const periodLabel = (iso, freq) => {
  const d = new Date(iso + "T00:00:00");
  return freq === "annual" ? `FY ${iso.slice(0, 7)}` : d.toLocaleDateString(undefined, { month: "short", year: "2-digit" });
};
export const growthColor = (v) => (v > 0 ? "text-teal-600" : v < 0 ? "text-red-600" : "");
