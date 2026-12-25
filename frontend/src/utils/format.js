export const fmtNumber = (v, digits = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits });

export const fmtCompact = (v) =>
  v === null || v === undefined ? "—" : Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 }).format(v);

export const fmtDateTime = (iso) => (iso ? new Date(iso).toLocaleString() : "—");
export const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString() : "—");
export const today = () =>
  new Date().toLocaleDateString(undefined, { weekday: "long", year: "numeric", month: "long", day: "numeric" });
