export const SEVERITY = {
  high: { tag: "bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300", box: "border-red-300 bg-red-50 dark:border-red-900 dark:bg-red-500/10" },
  medium: { tag: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300", box: "border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-500/10" },
  low: { tag: "bg-slate-100 text-slate-700 dark:bg-slate-700/60 dark:text-slate-200", box: "border-slate-300 bg-slate-50 dark:border-slate-700 dark:bg-slate-800/40" },
  error: { tag: "bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300" },
  warning: { tag: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" },
  info: { tag: "bg-slate-100 text-slate-700 dark:bg-slate-700/60 dark:text-slate-200" },
};

export const riskColor = (level) =>
  ({ Low: "#14b8a6", Moderate: "#f59e0b", Elevated: "#f97316", High: "#ef4444" })[level] || "#94a3b8";
export const reliabilityColor = (level) => ({ High: "#14b8a6", Medium: "#f59e0b", Low: "#ef4444" })[level] || "#94a3b8";
export const pct = (v, digits = 1) => (v == null ? "—" : `${Number(v).toFixed(digits)}%`);
export const AGENT_NAME = { fundamental: "Fundamental", technical: "Technical", news: "News", risk: "Risk" };
