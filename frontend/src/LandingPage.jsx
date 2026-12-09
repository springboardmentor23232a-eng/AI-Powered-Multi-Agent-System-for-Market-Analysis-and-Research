import { useEffect, useRef } from "react";
import "./landing.css";

const features = [
  ["Fundamental analysis", "Compare revenue, earnings, debt and valuation across fiscal years."],
  ["Technical analysis", "Read price trends, moving averages, RSI, MACD and next-session SMA50 signals."],
  ["Research history", "Reopen saved company reports and export your research as a PDF."],
];

const priceSeries = [66, 71, 65, 76, 74, 86, 82, 88, 83, 98, 94, 103, 97, 108, 104, 113, 108, 119, 117, 130, 124, 136, 132, 144];
const averageSeries = [62, 63, 65, 67, 69, 71, 74, 76, 78, 81, 84, 86, 89, 93, 96, 99, 103, 106, 110, 114, 118, 121, 125, 129];

function WorkspacePreview() {
  const chart = useRef(null);
  useEffect(() => {
    const canvas = chart.current;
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
    fill.addColorStop(0, "rgba(112, 231, 187, .25)");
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
  }, []);

  return <figure className="landing-preview">
    <figcaption><span className="landing-preview-dot" /> Technical Analysis <span>Illustrative preview</span></figcaption>
    <div className="landing-preview-body">
      <div className="landing-preview-title"><strong>Price &amp; trend</strong><span>Daily view</span></div>
      <div className="landing-plot">
        <canvas ref={chart} width="880" height="360" role="img"
          aria-label="Illustrative daily closing price and its 50-day moving average" />
      </div>
      <ul className="landing-legend"><li>Close</li><li>SMA50</li></ul>
      <dl className="landing-preview-metrics">
        <div><dt>Trend condition</dt><dd>Above SMA50</dd></div>
        <div><dt>Technical signals</dt><dd>RSI · MACD</dd></div>
      </dl>
    </div>
  </figure>;
}

export function LandingPage({ onSignIn, onRegister }) {
  return <div className="landing" id="home">
    <header className="landing-header">
      <a className="landing-brand" href="#home"><span className="brand-icon" aria-hidden="true">S</span> Stock Research Analyst</a>
      <nav aria-label="Landing page">
        <a href="#features">Features</a>
        <button type="button" className="btn outline" onClick={onSignIn}>Sign in <span aria-hidden="true">↗</span></button>
      </nav>
    </header>
    <main>
      <section className="landing-hero" aria-labelledby="landing-title">
        <div className="landing-intro">
          <p className="landing-eyebrow">Stock research workspace</p>
          <h1 id="landing-title">Follow the market.<br /><span>Understand the company.</span></h1>
          <p className="landing-lead">Bring live market data, annual statements and technical signals into one place. Save your findings so you can pick up where you left off.</p>
          <div className="landing-actions">
            <button type="button" className="btn primary" onClick={onRegister}>Create an account <span aria-hidden="true">→</span></button>
            <a href="#features">Explore features <span aria-hidden="true">↓</span></a>
          </div>
        </div>
        <WorkspacePreview />
      </section>
      <section className="landing-features" id="features" aria-labelledby="landing-features-title">
        <h2 id="landing-features-title">From company search to saved research</h2>
        <div className="landing-cards">
          {features.map(([title, description]) => <article key={title}>
            <h3>{title}</h3><p>{description}</p>
          </article>)}
        </div>
      </section>
    </main>
    <footer className="landing-footer">
      <a href="#home">Stock Research Analyst</a>
      <button type="button" className="text-button" onClick={onSignIn}>Sign in to your workspace →</button>
    </footer>
  </div>;
}
