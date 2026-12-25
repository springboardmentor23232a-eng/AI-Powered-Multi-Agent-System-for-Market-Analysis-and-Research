/**
 * Displays company profile metadata and Income Statement, Balance Sheet,
 * and Cash Flow tables fetched from yfinance.
 */
import { useState } from "react";
import { Building2, ExternalLink, Globe } from "lucide-react";

function formatLargeNumber(value) {
  if (value === null || value === undefined) return "N/A";
  const abs = Math.abs(value);
  if (abs >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${(value / 1e3).toFixed(1)}K`;
  return value.toLocaleString();
}

export default function FinancialsTable({ financialsData, loading }) {
  const [activeTab, setActiveTab] = useState("income_statement");

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-400">
        Loading company profile and financial statements...
      </div>
    );
  }

  if (!financialsData) return null;

  const { profile, source, source_url, fetched_at, missing_sections } =
    financialsData;
  const statement = financialsData[activeTab] || { dates: [], rows: [] };

  const tabs = [
    { key: "income_statement", label: "Income Statement" },
    { key: "balance_sheet", label: "Balance Sheet" },
    { key: "cash_flow", label: "Cash Flow" },
  ];

  return (
    <div className="space-y-5">
      {/* Company Profile Card */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Building2 className="h-5 w-5 text-emerald-400" />
            <h3 className="text-base font-semibold text-white">
              Company Profile — {profile.company_name || profile.symbol}
            </h3>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
            <span>Source: {source}</span>
            <span>{new Date(fetched_at).toLocaleString()}</span>
            <a
              href={source_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-sky-400 hover:underline"
            >
              Financials Link <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-slate-400">Sector</div>
            <div className="mt-1 font-medium text-white">
              {profile.sector || "N/A"}
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-slate-400">Industry</div>
            <div className="mt-1 font-medium text-white">
              {profile.industry || "N/A"}
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-slate-400">Country</div>
            <div className="mt-1 font-medium text-white">
              {profile.country || "N/A"}
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-slate-400">Employees</div>
            <div className="mt-1 font-medium text-white">
              {profile.full_time_employees
                ? profile.full_time_employees.toLocaleString()
                : "N/A"}
            </div>
          </div>
        </div>

        {profile.business_summary && (
          <p className="mt-4 text-xs leading-relaxed text-slate-300 line-clamp-4">
            {profile.business_summary}
          </p>
        )}

        {profile.website && (
          <a
            href={profile.website}
            target="_blank"
            rel="noreferrer"
            className="mt-3 inline-flex items-center gap-1.5 text-xs text-emerald-400 hover:underline"
          >
            <Globe className="h-3.5 w-3.5" />
            {profile.website}
          </a>
        )}
      </div>

      {/* Financial Statements Tabs */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex gap-2">
            {tabs.map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveTab(tab.key)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  activeTab === tab.key
                    ? "bg-emerald-500 text-slate-950"
                    : "bg-slate-950 text-slate-400 border border-slate-800 hover:text-white"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {missing_sections?.length > 0 && (
            <span className="text-xs text-amber-400">
              Missing: {missing_sections.join(", ")}
            </span>
          )}
        </div>

        {statement.rows.length === 0 ? (
          <p className="text-sm text-slate-500 py-6 text-center">
            No {tabs.find((t) => t.key === activeTab)?.label} data available for{" "}
            {profile.symbol}.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-4 font-medium">Metric</th>
                  {statement.dates.map((d) => (
                    <th key={d} className="py-2 px-3 text-right font-medium">
                      {d}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {statement.rows.map((row) => (
                  <tr key={row.metric} className="hover:bg-slate-800/30">
                    <td className="py-2 pr-4 font-medium text-slate-200">
                      {row.metric}
                    </td>
                    {statement.dates.map((d) => (
                      <td
                        key={d}
                        className="py-2 px-3 text-right font-mono text-slate-300"
                      >
                        {formatLargeNumber(row[d])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
