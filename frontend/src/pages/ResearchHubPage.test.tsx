import { describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { renderToString } from "react-dom/server";
import ResearchHubPage from "./ResearchHubPage";

describe("ResearchHubPage component", () => {
  it("renders the multi-agent research pipeline banner and launch card", () => {
    const html = renderToString(
      <MemoryRouter>
        <ResearchHubPage />
      </MemoryRouter>
    );

    expect(html).toContain("Multi-Agent Research Pipeline");
    expect(html).toContain("Launch New Stock Research");
    expect(html).toContain("20<!-- --> Equities");
    expect(html).toContain("NSE");
    expect(html).toContain("BSE");
    expect(html).toContain("TCS");
    expect(html).toContain("INFY");
    expect(html).toContain("Multi-Agent Workflow Stages");
  });

  it("lists all 7 workflow stages matching the project spec", () => {
    const html = renderToString(
      <MemoryRouter>
        <ResearchHubPage />
      </MemoryRouter>
    );

    expect(html).toContain("Supervisor Planner");
    expect(html).toContain("Fundamental Agent");
    expect(html).toContain("Technical Agent");
    expect(html).toContain("News &amp; Sentiment");
    expect(html).toContain("Risk &amp; Contradiction");
    expect(html).toContain("Deterministic Verifier");
    expect(html).toContain("Dossier Synthesizer");
  });
});

