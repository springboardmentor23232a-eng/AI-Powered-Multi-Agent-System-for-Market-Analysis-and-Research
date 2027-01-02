import { useEffect, useRef, useState } from "react";
import "./landing.css";

const agents = [
  {
    tag: "Module 3 · Fundamentals",
    title: "Fundamental Analysis Agent",
    description: "Evaluates revenue, net income, EBITDA, debt ratios, P/E, P/B, ROE, peer benchmarks, and ML profitability forecasts.",
  },
  {
    tag: "Module 4 · Technicals",
    title: "Technical Analysis Agent",
    description: "Computes SMA, EMA, RSI (14), MACD, annualized volatility, and interactive Plotly trend charts with regime signals.",
  },
  {
    tag: "Module 5 · Intelligence",
    title: "News & Sentiment Agent",
    description: "Retrieves recent financial news and official disclosures (SEC EDGAR / NSE / BSE), classifies sentiment, and flags events.",
  },
  {
    tag: "Module 6 · Safeguards",
    title: "Risk Analysis Agent",
    description: "Measures maximum drawdown, financial/sector risks, stale or missing data, and detects cross-agent conflicts.",
  },
  {
    tag: "Module 7 · LangGraph",
    title: "Supervisor Orchestrator",
    description: "Coordinates planning, parallel agent execution, bounded retries, and tool-calling LLM synthesis without inventing data.",
  },
  {
    tag: "Module 8 · Deliverables",
    title: "Consolidated Reports",
    description: "Separates reported facts, calculated metrics, and AI interpretations with source links, timestamps, and PDF/MD export.",
  },
];

const workflowSteps = [
  ["01", "Search & Collect", "Query NSE, BSE, NASDAQ, or NYSE tickers and validate OHLCV & financial statements."],
  ["02", "Run Specialized Agents", "LangGraph dispatches Fundamental, Technical, and News & Sentiment agents with retries."],
  ["03", "Audit & Detect Conflicts", "Risk Agent cross-checks volatility, drawdown, and disagreements across agent findings."],
  ["04", "Export & Track", "Inspect interactive Plotly charts and export structured PDF, Markdown, or JSON reports."],
];

const previewTabs = {
  technical: {
    badge: "Technical Analysis",
    title: "Price & SMA50 Regime",
    subtitle: "Daily OHLCV · Plotly",
    metrics: [
      ["Trend condition", "Above SMA50"],
      ["Indicators", "RSI · MACD · EMA"],
    ],
  },
  fundamental: {
    badge: "Fundamental Analysis",
    title: "Revenue & Profitability",
    subtitle: "Annual Statements",
    metrics: [
      ["Valuation", "P/E · P/B · ROE"],
      ["Forecast", "Random Forest FY+1"],
    ],
  },
  risk: {
    badge: "Risk Assessment",
    title: "Drawdown & Conflicts",
    subtitle: "Cross-Agent Audit",
    metrics: [
      ["Risk metrics", "Volatility · Max DD"],
      ["Data quality", "Missing & Stale Checks"],
    ],
  },
};

const priceSeries = [66, 71, 65, 76, 74, 86, 82, 88, 83, 98, 94, 103, 97, 108, 104, 113, 108, 119, 117, 130, 124, 136, 132, 144];
const averageSeries = [62, 63, 65, 67, 69, 71, 74, 76, 78, 81, 84, 86, 89, 93, 96, 99, 103, 106, 110, 114, 118, 121, 125, 129];

function WorkspacePreview() {
  const chart = useRef(null);
  const [activeTab, setActiveTab] = useState("technical");
  const current = previewTabs[activeTab];

  useEffect(() => {
    const canvas = chart.current;
    if (!canvas) return;
    const context = canvas.getContext("2d");
    if (!context) return;
    const width = canvas.width;
    const height = canvas.height;
    const x = (index) => 5 + index * (width - 12) / (priceSeries.length - 1);
    const y = (value) => height - 15 - (value - 52) * (height - 35) / 100;
    function trace(series) {
      context.beginPath();
      series.forEach((value, index) => {
        if (index === 0) context.moveTo(x(index), y(value));
        else context.lineTo(x(index), y(value));
      });
    }
    context.clearRect(0, 0, width, height);
    trace(priceSeries);
    context.lineTo(x(priceSeries.length - 1), height);
    context.lineTo(x(0), height);
    context.closePath();
    const fill = context.createLinearGradient(0, 0, 0, height);
    fill.addColorStop(0, "rgba(112, 231, 187, .28)");
    fill.addColorStop(1, "rgba(112, 231, 187, 0)");
    context.fillStyle = fill;
    context.fill();
    trace(averageSeries);
    context.strokeStyle = "#8ca5ff";
    context.lineWidth = 3;
    context.setLineDash([9, 8]);
    context.stroke();
    trace(priceSeries);
    context.strokeStyle = "#83ecc5";
    context.lineWidth = 4;
    context.setLineDash([]);
    context.lineJoin = "round";
    context.stroke();
  }, [activeTab]);

  return (
    <figure className="landing-preview">
      <figcaption>
        <span className="landing-preview-dot" />
        <span>{current.badge}</span>
        <div className="landing-preview-tabs" role="tablist" aria-label="Preview modes">
          {Object.entries(previewTabs).map(([key, item]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={activeTab === key}
              className={activeTab === key ? "active" : ""}
              onClick={() => setActiveTab(key)}
            >
              {key === "technical" ? "Tech" : key === "fundamental" ? "Fund" : "Risk"}
            </button>
          ))}
        </div>
      </figcaption>
      <div className="landing-preview-body">
        <div className="landing-preview-title">
          <strong>{current.title}</strong>
          <span>{current.subtitle}</span>
        </div>
        <div className="landing-plot">
          <canvas
            ref={chart}
            width="880"
            height="340"
            role="img"
            aria-label="Illustrative daily closing price and its 50-day moving average"
          />
        </div>
        <ul className="landing-legend">
          <li>Close</li>
          <li>SMA50</li>
        </ul>
        <dl className="landing-preview-metrics">
          {current.metrics.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </figure>
  );
}

export function LandingPage({ onSignIn, onRegister }) {
  return (
    <div className="landing" id="home">
      <header className="landing-header">
        <a className="landing-brand" href="#home">
          <span className="brand-icon" aria-hidden="true">S</span>
          <span>Stock Research Analyst</span>
        </a>
        <nav aria-label="Landing page">
          <a href="#features">Agents</a>
          <a href="#workflow">Workflow</a>
          <button type="button" className="btn outline" onClick={onSignIn}>
            Sign in <span aria-hidden="true">↗</span>
          </button>
        </nav>
      </header>

      <main>
        <section className="landing-hero" aria-labelledby="landing-title">
          <div className="landing-intro">
            <p className="landing-eyebrow">Multi-Agent Stock Research Platform</p>
            <h1 id="landing-title">
              Follow the market.
              <br />
              <span>Understand the company.</span>
            </h1>
            <p className="landing-lead">
              Coordinate specialized Fundamental, Technical, News &amp; Sentiment, and Risk agents through LangGraph.
              Verify every metric with source links, interactive charts, and exportable research reports.
            </p>
            <div className="landing-pills" aria-label="Supported capabilities">
              <span>NSE · BSE · NASDAQ · NYSE</span>
              <span>LangGraph Supervisor</span>
              <span>Plotly Interactive Charts</span>
              <span>PDF &amp; Markdown Export</span>
            </div>
            <div className="landing-actions">
              <button type="button" className="btn primary" onClick={onRegister}>
                Create an account <span aria-hidden="true">→</span>
              </button>
              <button type="button" className="btn outline" onClick={onSignIn}>
                Sign in to workspace
              </button>
            </div>
          </div>
          <WorkspacePreview />
        </section>

        <section className="landing-features" id="features" aria-labelledby="landing-features-title">
          <div className="landing-section-head">
            <p className="landing-eyebrow">Specialized Architecture</p>
            <h2 id="landing-features-title">Six coordinated modules from search to report</h2>
          </div>
          <div className="landing-cards">
            {agents.map((agent) => (
              <article key={agent.title}>
                <span className="landing-card-tag">{agent.tag}</span>
                <h3>{agent.title}</h3>
                <p>{agent.description}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-workflow" id="workflow" aria-labelledby="landing-workflow-title">
          <div className="landing-section-head">
            <p className="landing-eyebrow">End-to-End Pipeline</p>
            <h2 id="landing-workflow-title">How a research task runs</h2>
          </div>
          <div className="landing-steps">
            {workflowSteps.map(([num, title, desc]) => (
              <div className="landing-step" key={num}>
                <span className="landing-step-num">{num}</span>
                <h3>{title}</h3>
                <p>{desc}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="landing-cta" aria-label="Get started">
          <div>
            <h2>Ready to run your next stock research task?</h2>
            <p>Sign in or create an account to access watchlists, live market data, and multi-agent reports.</p>
          </div>
          <div className="landing-actions">
            <button type="button" className="btn primary" onClick={onRegister}>
              Get started free <span aria-hidden="true">→</span>
            </button>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <a href="#home">Stock Research Analyst · Multi-Agent Workspace</a>
        <button type="button" className="text-button" onClick={onSignIn}>
          Sign in to your workspace →
        </button>
      </footer>
    </div>
  );
}
