import { renderToString } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { EvolutionPanel } from "./EvolutionPanel";
import type { ResearchComparison, TaskSummary } from "../api/types";

describe("EvolutionPanel", () => {
  it("renders empty state when no prior version exists", () => {
    const html = renderToString(
      <MemoryRouter>
        <EvolutionPanel
          comparison={{ has_prior: false, ticker: "TCS", market: "NSE", counts: {}, incomparability_notes: [], findings: [] }}
          versions={[]}
          currentTaskId="t2"
          selectedBaselineId=""
          onSelectBaseline={vi.fn()}
        />
      </MemoryRouter>
    );
    expect(html).toContain("No Prior Research Version Available");
  });

  it("renders findings, distinguishes RESOLVED from INCOMPARABLE, and renders version selector", () => {
    const versions: TaskSummary[] = [
      { task_id: "t2", ticker: "TCS", market: "NSE", requested_period: "2y", status: "completed", created_at: "2026-11-05T12:00:00Z", completed_at: "2026-11-05T12:01:00Z" },
      { task_id: "t1", ticker: "TCS", market: "NSE", requested_period: "2y", status: "completed", created_at: "2026-11-01T12:00:00Z", completed_at: "2026-11-01T12:01:00Z" },
    ];
    const comparison: ResearchComparison = {
      has_prior: true,
      ticker: "TCS",
      market: "NSE",
      baseline_task: {
        task_id: "t1",
        created_at: "2026-11-01T12:00:00Z",
        completed_at: "2026-11-01T12:01:00Z",
        status: "completed",
        requested_period: "2y",
        fiscal_year: 2025,
        total_claims: 40,
        verified_claims: 40,
        evidence_percent: 100,
        source_count: 5,
        latest_retrieved_at: "2026-11-01T12:00:00Z",
      },
      current_task: {
        task_id: "t2",
        created_at: "2026-11-05T12:00:00Z",
        completed_at: "2026-11-05T12:01:00Z",
        status: "completed",
        requested_period: "2y",
        fiscal_year: 2025,
        total_claims: 42,
        verified_claims: 42,
        evidence_percent: 100,
        source_count: 6,
        latest_retrieved_at: "2026-11-05T12:00:00Z",
      },
      counts: { NEW: 1, RESOLVED: 1, INCOMPARABLE: 1 },
      incomparability_notes: ["Analysis period changed (1y vs 2y)"],
      findings: [
        { dimension: "financial_health", name: "margin_deterioration", status: "RESOLVED", before: "warning", after: null, detail: "No longer triggered" },
        { dimension: "corporate_events", name: "events", status: "INCOMPARABLE", before: null, after: null, detail: "News agent unavailable in one run" },
        { dimension: "hidden_risks", name: "new_risk", status: "NEW", before: null, after: "high", detail: "New high risk" },
      ],
    };

    const html = renderToString(
      <MemoryRouter>
        <EvolutionPanel
          comparison={comparison}
          versions={versions}
          currentTaskId="t2"
          selectedBaselineId="t1"
          onSelectBaseline={vi.fn()}
        />
      </MemoryRouter>
    );

    expect(html).toContain("Historical Research Evolution");
    expect(html).toContain("No longer triggered");
    expect(html).toContain("News agent unavailable in one run");
    expect(html).toContain("Analysis period changed (1y vs 2y)");
    expect(html).toContain("Baseline research version");
  });
});
