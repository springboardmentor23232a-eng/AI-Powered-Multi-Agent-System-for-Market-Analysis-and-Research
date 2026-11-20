import { describe, expect, it } from "vitest";
import { renderToString } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import LandingPage from "./LandingPage";

describe("LandingPage Component", () => {
  it("renders the single main h1 heading and required tagline", () => {
    const html = renderToString(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(html).toContain("Research Smarter.");
    expect(html).toContain("Verify Everything.");
    expect(html).toContain("<h1");
    // Ensure only one h1 exists
    const h1Count = (html.match(/<h1\b/g) || []).length;
    expect(h1Count).toBe(1);
  });

  it("renders the skip to main content link for accessibility", () => {
    const html = renderToString(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(html).toContain('href="#main-content"');
    expect(html).toContain("Skip to main content");
  });

  it("renders calls to action for signing up and starting research", () => {
    const html = renderToString(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(html).toContain("Start Research Free");
    expect(html).toContain('href="/register"');
    expect(html).toContain('href="/login"');
  });

  it("renders the synthetic preview component with required label", () => {
    const html = renderToString(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(html).toContain("Example, synthetic data");
    expect(html).toContain("Tata Consultancy Services");
    expect(html).toContain("Agent Signal Alignment");
    expect(html).toContain("Typed Evidence Ledger");
  });

  it("renders the 5-step multi-agent architecture process", () => {
    const html = renderToString(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(html).toContain("Plan &amp; Cache");
    expect(html).toContain("Parallel Agents");
    expect(html).toContain("Risk &amp; Contradictions");
    expect(html).toContain("Claim Verification");
    expect(html).toContain("Dossier Assembly");
  });

  it("renders the compliance notice and not investment advice disclaimer", () => {
    const html = renderToString(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(html).toContain("Important Notice: Not Investment Advice");
  });
});
