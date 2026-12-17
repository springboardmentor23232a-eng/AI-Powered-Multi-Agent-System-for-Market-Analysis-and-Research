import { Link } from 'react-router-dom'
import { Card } from '../components/ui'

// A static map from the project document's modules and features to where each one can be seen in the app and
// which test file or notebook checks it. No status numbers: this page documents, it does not measure.
// Research links use /research/latest, which opens your most recent completed research.
const R = '/research/latest'
const STOCK = '/stock/NSE/INFY'

const MODULES = [
  {
    n: 1, name: 'Authentication and workspace', proof: ['backend/tests/test_auth.py', 'backend/tests/test_workspace.py', 'backend/tests/test_history.py'],
    features: [
      ['Register and log in (bcrypt, JWT cookie, CSRF)', 'Register / Login pages', '/register'],
      ['Research history and recently viewed stocks', 'Dashboard, “Recent research” and “Recently viewed”', '/'],
      ['Watchlist and saved comparisons', 'Dashboard watchlist; Compare page', '/compare'],
      ['Preferences: market, period, new trader / professional view', 'Dashboard, “Preferences”', '/'],
    ],
  },
  {
    n: 2, name: 'Stock search and market data', proof: ['backend/tests/test_market_data.py', 'notebooks/01_data_cleaning.ipynb'],
    features: [
      ['Search by name or ticker across NSE, BSE, NASDAQ, NYSE', 'Dashboard, “Research a stock”', '/'],
      ['Price history with validation (OHLCV) and company profile', 'Stock page, price chart', STOCK],
      ['Data sources with timestamps and hashes', 'Data sources page', '/sources'],
    ],
  },
  {
    n: 3, name: 'Fundamental Analysis Agent', proof: ['backend/tests/test_fundamentals.py', 'backend/tests/test_ml.py', 'notebooks/02_financial_stability_model.ipynb'],
    features: [
      ['Revenue, earnings, profitability, debt, P/E, P/B, ROE', 'Research page, financial metrics', `${R}#fundamental`],
      ['Peer comparison (e.g. Infosys vs TCS)', 'Research page, peer comparison', `${R}#fundamental`],
      ['Financial stability model (96.0% test accuracy)', 'Research page, fundamental summary', `${R}#fundamental`],
      ['Missing or inconsistent data flags', 'Research page, “Price data quality”', `${R}#fundamental`],
    ],
  },
  {
    n: 4, name: 'Technical Analysis Agent', proof: ['backend/tests/test_indicators.py', 'backend/tests/test_technical_agent.py', 'backend/tests/test_comparison.py', 'notebooks/03_trend_model.ipynb'],
    features: [
      ['SMA, EMA, RSI, MACD and volatility', 'Research page, technical analysis', `${R}#technical`],
      ['Predefined conditions and signals', 'Research page, “What the indicators show”', `${R}#technical`],
      ['Trend model: Rising / Stable / Dropping (94.3%)', 'Research page, technical analysis', `${R}#technical`],
      ['Multi-stock comparison and similar companies', 'Compare page', '/compare'],
    ],
  },
  {
    n: 5, name: 'News and Sentiment Analysis Agent', proof: ['backend/tests/test_news.py', 'notebooks/04_news_sentiment.ipynb'],
    features: [
      ['News and press releases with links and dates', 'Research page, news', `${R}#news`],
      ['Sentiment, event tags and key figures', 'Research page, news items', `${R}#news`],
      ['Unconfirmed-language flags and conflicting reports', 'Research page, news (detailed view)', `${R}#news`],
      ['No news means “unavailable”, never invented items', 'Research page with a simulated news failure (demo mode)', `${R}#supervisor-timeline`],
    ],
  },
  {
    n: 6, name: 'Risk Analysis Agent', proof: ['backend/tests/test_risk.py', 'notebooks/05_risk_validation.ipynb'],
    features: [
      ['1. Historical volatility, VaR and beta', 'Research page, Risk, “Historical volatility” (detailed view)', `${R}#risk-volatility`],
      ['2. Maximum drawdown with dates', 'Research page, Risk, “Drawdown”', `${R}#risk-drawdown`],
      ['3. Financial and sector risks', 'Research page, Risk, “Financial risks” (detailed view)', `${R}#risk-financial`],
      ['4. Conflicts between agents', 'Research page, Risk, “Agents disagree”', `${R}#risk-conflicts`],
      ['5. Missing or outdated data', 'Research page, Risk, “Missing or outdated information”', `${R}#risk-data-issues`],
      ['6. Scenarios and stress tests (historical ranges)', 'Research page, Risk, “Scenarios”', `${R}#risk-scenarios`],
      ['7. Risk level, reliability, uncertainty', 'Research page, Risk, top cards and “Why this risk level”', `${R}#risk`],
    ],
  },
  {
    n: 7, name: 'Supervisor Agent (LangGraph)', proof: ['backend/tests/test_supervisor.py'],
    features: [
      ['1. Understand the request', 'Dashboard, “New research”, “Understand request”', '/'],
      ['2. Plan the steps', 'Dashboard, “Planned steps” (before starting)', '/'],
      ['3. Assign tasks to agents', 'Research page, timeline, click a track: “Input given”', `${R}#supervisor-timeline`],
      ['4. Track progress and outputs', 'Research page, Supervisor timeline (updates every 1.5 s)', `${R}#supervisor-timeline`],
      ['5. Validate structured results', 'Timeline, click a track: “Validation”', `${R}#supervisor-timeline`],
      ['6. Failed retrieval and incomplete outputs', 'Timeline: N (not available) and F* (finished with gaps)', `${R}#supervisor-timeline`],
      ['7. Retry failed steps within limits', 'Timeline: E and T marks, “Retry this step” button', `${R}#supervisor-timeline`],
      ['8. Conflicting findings', 'Report, “Conflicting findings” (found by Risk agent / Supervisor)', `${R}#risk-conflicts`],
      ['9. Report when the required analyses are complete', 'Timeline footer: “Report: Complete / Partial”', `${R}#supervisor-timeline`],
    ],
  },
]

const EXTRAS = [
  ['PDF report with the “Research process” section', 'Research page, Download PDF', `${R}#supervisor-timeline`],
  ['Excel export (11 sheets: summary, process, prices, indicators, fundamentals, news, risk, scenarios, conflicts, data issues, sources)', 'Research page, Download Excel', `${R}#supervisor-timeline`],
  ['Model and calculation results as Excel files', 'data/processed/model_results.xlsx and risk_validation_results.xlsx (written by notebooks 03, 04 and 05)', null],
]

function Where({ text, to }) {
  return to ? <Link to={to} className="text-orange-400 hover:underline">{text}</Link> : <span className="text-beige-300">{text}</span>
}

export default function CoveragePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-beige-50">Project coverage</h1>
        <p className="mt-1 max-w-3xl text-sm text-beige-400">
          Every module and feature of the project document, where to see it in the app and the test file or notebook that checks it.
          Links to the research page open your most recent completed research (run one from the Dashboard first). Parts shown only in the detailed view are marked.
        </p>
      </div>
      {MODULES.map((m) => (
        <Card key={m.n} title={`Module ${m.n} · ${m.name}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-beige-500">
                  <th className="pb-2 pr-4 font-medium">Feature</th>
                  <th className="pb-2 font-medium">Where to see it</th>
                </tr>
              </thead>
              <tbody>
                {m.features.map(([feature, where, to]) => (
                  <tr key={feature} className="border-t border-ink-800 align-top">
                    <td className="py-2 pr-4 text-beige-100">{feature}</td>
                    <td className="py-2"><Where text={where} to={to} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs text-beige-500">
            Checked by: {m.proof.map((p, i) => <span key={p}>{i > 0 && ', '}<code className="text-beige-300">{p}</code></span>)}
          </p>
        </Card>
      ))}
      <Card title="Proof and exports">
        <table className="w-full text-sm">
          <tbody>
            {EXTRAS.map(([feature, where, to]) => (
              <tr key={feature} className="border-t border-ink-800 first:border-0 align-top">
                <td className="py-2 pr-4 text-beige-100">{feature}</td>
                <td className="py-2"><Where text={where} to={to} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}
