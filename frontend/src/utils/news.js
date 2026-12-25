export const SENTIMENT = {
  positive: { label: "Positive", tag: "bg-teal-100 text-teal-800 dark:bg-teal-500/15 dark:text-teal-300", bar: "bg-teal-500", text: "text-teal-600" },
  neutral: { label: "Neutral", tag: "bg-slate-100 text-slate-700 dark:bg-slate-700/60 dark:text-slate-200", bar: "bg-slate-400", text: "text-slate-500" },
  negative: { label: "Negative", tag: "bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300", bar: "bg-red-500", text: "text-red-600" },
};

export const LEVEL = {
  High: { box: "border-red-300 bg-red-50 dark:border-red-900 dark:bg-red-500/10", text: "text-red-700 dark:text-red-300" },
  Medium: { box: "border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-500/10", text: "text-amber-800 dark:text-amber-300" },
  Low: { box: "border-teal-300 bg-teal-50 dark:border-teal-800 dark:bg-teal-500/10", text: "text-teal-800 dark:text-teal-300" },
};

export const overallColor = (label) =>
  label === "Positive" ? "#14b8a6" : label === "Negative" ? "#ef4444" : label === "Mixed" ? "#f59e0b" : "#94a3b8";

/** "Negative · 98% confidence" (model), "Negative · strength 62%" (word list) or "Neutral · by filing type". */
export function sentimentText(s) {
  const base = SENTIMENT[s.label]?.label || s.label;
  if (s.confidence_kind === "not_assessed") return `${base} · by filing type`;
  if (s.confidence == null) return base;
  const n = Math.round(s.confidence * 100);
  return s.confidence_kind === "model_probability" ? `${base} · ${n}% confidence` : s.label === "neutral" && n === 0 ? `${base} · no cues found` : `${base} · strength ${n}%`;
}

export const pctOf = (n, total) => (total ? Math.round((n / total) * 100) : 0);
