export const KIND = {
  fact: { label: "Factual", title: "Factual data: a value exactly as retrieved from a source", cls: "bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-300" },
  calc: { label: "Calculated", title: "Calculated metric: computed by the platform from factual data", cls: "bg-teal-100 text-teal-800 dark:bg-teal-500/15 dark:text-teal-300" },
  rule: { label: "Rule-based", title: "Rule-based interpretation: produced by fixed rules or templates, not written by an AI model", cls: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" },
  ai: { label: "AI-generated", title: "AI-generated interpretation: wording written by a language model from the stored results. Its numbers and citations were checked against the stored data", cls: "bg-violet-100 text-violet-800 dark:bg-violet-500/15 dark:text-violet-300" },
  mixed: { label: "Mixed", title: "Rows are labelled individually", cls: "bg-slate-100 text-slate-700 dark:bg-slate-700/60 dark:text-slate-200" },
};
export const ANALYSIS_LABEL = { fundamental: "Fundamental analysis", technical: "Technical analysis", news: "News and sentiment", risk: "Risk analysis" };
