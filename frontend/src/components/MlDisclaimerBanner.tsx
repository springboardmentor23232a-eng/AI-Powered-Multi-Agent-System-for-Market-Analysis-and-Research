import Icon from "./Icon";

const ML_MODULE_DISCLOSURES = [
  {
    code: "M3",
    name: "Fundamental Health",
    model: "Peer Cohort Isolation Forest",
    scope: "Live UI scores peer financial-ratio rarity via Isolation Forest alongside deterministic weighted health scores. External bankruptcy ML remains blocked for live equities.",
  },
  {
    code: "M4",
    name: "Technical Scenario",
    model: "Ridge ML (Experimental Scenario)",
    scope: "Experimental 4-feature causal Ridge ML scenario cone anchored at current holding price (16-equity future volatility ROC-AUC: 66.68%, not an accepted predictive model). Visualization only.",
  },
  {
    code: "M5",
    name: "News & Sentiment",
    model: "Multinomial Naive Bayes + Lexicon",
    scope: "Advisory headline polarity scoring separate from deterministic event extraction. Does not infer unconfirmed corporate actions.",
  },
  {
    code: "M6",
    name: "Risk & Anomaly",
    model: "20D Window Isolation Forest",
    scope: "Scores 20-day return, volatility, and drawdown windows alongside 95% historical daily tail loss. Does not replace deterministic risk rules or contradiction checks.",
  },
  {
    code: "M7",
    name: "Supervisor Orchestration",
    model: "LangGraph + Advisory NB Telemetry",
    scope: "Deterministic LangGraph routing, retries and verification remain authoritative. Experimental claim-to-agent attribution research is not evidence of independent supervisor routing accuracy.",
  },
];

export default function MlDisclaimerBanner({ compact = false }: { compact?: boolean }) {
  if (compact) {
    return (
      <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 px-4 py-3 text-[11px] leading-relaxed text-zinc-400">
        <div className="font-semibold text-amber-300 mb-1">
          Advisory ML &amp; AI Methodology Disclosure (M3–M7)
        </div>
        <p>
          Machine learning outputs across Fundamental Peer Isolation Forest (M3), Technical Ridge ML
          experimental scenario cone (M4, not an accepted predictive model), News Multinomial NB Sentiment (M5),
          Risk 20D Window Isolation Forest (M6), and Supervisor Orchestration telemetry (M7, where deterministic
          LangGraph routing, retries, and verification remain authoritative) are strictly advisory and
          informational. Deterministic sourced data (<code className="text-zinc-300">FACT</code>) and
          reproducible calculations (<code className="text-zinc-300">CALC</code>) remain authoritative. Nothing
          on this platform constitutes investment, financial, legal, or tax advice.
        </p>
      </div>
    );
  }

  return (
    <section
      aria-label="Machine Learning & AI Methodology Disclosure"
      className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 sm:p-6 shadow-xl space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#282D36] pb-3">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-amber-500/10 text-amber-400 ring-1 ring-amber-500/20">
            <Icon name="shield" size={15} />
          </span>
          <div>
            <h3 className="text-xs sm:text-sm font-bold text-white tracking-tight">
              ML &amp; AI Methodology Disclosure (Modules M3–M7)
            </h3>
            <p className="text-[11px] text-zinc-400">
              Advisory statistical models · Non-overriding over deterministic FACT / CALC verification
            </p>
          </div>
        </div>
        <span className="rounded-full bg-zinc-800/80 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-300 ring-1 ring-[#282D36]">
          Informational Only · Not Investment Advice
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {ML_MODULE_DISCLOSURES.map((m) => (
          <div
            key={m.code}
            className="rounded-xl border border-[#282D36] bg-[#171A20]/70 p-3 space-y-1.5"
          >
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-bold text-emerald-400">{m.code}</span>
              <span className="text-[10px] font-mono text-zinc-400 truncate">{m.model}</span>
            </div>
            <div className="text-xs font-semibold text-zinc-200">{m.name}</div>
            <p className="text-[11px] leading-relaxed text-zinc-400">{m.scope}</p>
          </div>
        ))}
      </div>

      <p className="text-[11px] leading-relaxed text-zinc-400 border-t border-[#282D36] pt-3">
        <strong className="text-zinc-300">Important Notice:</strong> Historical backtests, benchmark scores, and
        volatility scenarios do not guarantee future market performance. All machine learning signals are
        displayed solely as analytical context alongside verified source provenance and are never used to
        fabricate missing data or override conflicting agent findings.
      </p>
    </section>
  );
}
