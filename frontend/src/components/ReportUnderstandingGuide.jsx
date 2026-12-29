import React, { useEffect } from 'react';
import {
  Building2,
  Globe,
  BarChart3,
  TrendingUp,
  MessageSquare,
  Shield,
  X,
  HelpCircle,
} from 'lucide-react';

const SECTION_META = {
  overview: {
    label: 'Company Overview Guide',
    subtitle: 'Executive thesis, rating, confidence, specialist findings & SWOT',
    icon: Building2,
  },
  market: {
    label: 'Market Research Guide',
    subtitle: 'Scale, liquidity, market sensitivity & return trends',
    icon: Globe,
  },
  financials: {
    label: 'Financial Analysis Guide',
    subtitle: 'Valuation multiples, profitability, cash flow & bank accounting rules',
    icon: BarChart3,
  },
  technical: {
    label: 'Technical Analysis Guide',
    subtitle: 'Reading price charts, moving averages, momentum & volume',
    icon: TrendingUp,
  },
  sentiment: {
    label: 'Sentiment Analysis Guide',
    subtitle: 'Interpreting media tone, catalysts, events & conflicting headlines',
    icon: MessageSquare,
  },
  risk: {
    label: 'Risk Analysis Guide',
    subtitle: 'Historical volatility vs. hypothetical stress-test modeling',
    icon: Shield,
  },
};

function GuideItem({ term, value = null, meaning, whyMatters, howToUnderstand }) {
  const isMuted =
    !value || value === 'Unavailable' || value === 'Not Applicable';

  return (
    <div className="p-3 rounded-xl bg-[#F8FAFC] border border-gray-200/80 hover:border-[#9bd946]/80 transition space-y-1.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-extrabold text-[#111318] text-[13px] tracking-tight">
          {term}
        </h4>
        {value != null && value !== '' && (
          <span
            className={`px-2 py-0.5 rounded-full text-[11px] font-black border shrink-0 ${
              isMuted
                ? 'bg-gray-100 text-gray-500 border-gray-200'
                : 'bg-[#f4fce8] text-[#1f4631] border-[#9bd946]/70'
            }`}
          >
            {value}
          </span>
        )}
      </div>
      <div className="space-y-1 text-[11.5px] leading-snug">
        <p className="text-gray-700">
          <strong className="text-[#111318]">Meaning: </strong>
          {meaning}
        </p>
        <p className="text-gray-600">
          <strong className="text-[#111318]">Why it matters: </strong>
          {whyMatters}
        </p>
        <p className="text-gray-600">
          <strong className="text-[#111318]">How to understand the value: </strong>
          {howToUnderstand}
        </p>
      </div>
    </div>
  );
}

export default function ReportUnderstandingGuide({
  open,
  onClose,
  activeSection, // null | 'market' | 'financials' | 'technical' | 'sentiment' | 'risk'
  context = {},
}) {
  // Disable background scrolling and support Escape key while modal is open
  useEffect(() => {
    if (!open) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);

    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open, onClose]);

  if (!open) return null;

  const sectionKey = activeSection || 'overview';
  const meta = SECTION_META[sectionKey] || SECTION_META.overview;
  const SectionIcon = meta.icon;

  const {
    ticker = '',
    currSymbol = '$',
    marketCapFormatted = 'Unavailable',
    volumeFormatted = 'Unavailable',
    betaValue = null,
    betaFormatted = 'Unavailable',
    ret30d = 'Unavailable',
    ret90d = 'Unavailable',
    marketCapCategory = 'Unavailable',
    sector = 'Unavailable',
    industry = 'Unavailable',
    peValue = null,
    peFmt = 'Unavailable',
    forwardPeValue = null,
    forwardPeFmt = 'Unavailable',
    pbValue = null,
    pbFmt = 'Unavailable',
    roeValue = null,
    roeFmt = 'Unavailable',
    revGrowthFmt = 'Unavailable',
    marginFmt = 'Unavailable',
    fcfFmt = 'Unavailable',
    deFmt = 'Unavailable',
    peerCount = 0,
    healthScore = 'Unavailable',
    isBank = false,
    sma50Fmt = 'Unavailable',
    sma200Fmt = 'Unavailable',
    ema12Fmt = 'Unavailable',
    ema26Fmt = 'Unavailable',
    rsiValue = null,
    rsiFmt = 'Unavailable',
    macdFmt = 'Unavailable',
    macdSignalFmt = 'Unavailable',
    trendDirection = 'Unavailable',
    momentumState = 'Unavailable',
    goldenOrDeathCross = null,
    sentimentLabel = 'Unavailable',
    sentimentScore = null,
    sentimentScoreFmt = 'Unavailable',
    posCount = 0,
    negCount = 0,
    neutralCount = 0,
    sampleSize = 0,
    posCatalystCount = 0,
    negCatalystCount = 0,
    eventCount = 0,
    conflictingNews = false,
    upcomingEarnings = 'Unavailable',
    riskLevel = 'Unavailable',
    riskScore = null,
    riskScoreFmt = 'Unavailable',
    volatilityFmt = 'Unavailable',
    drawdownFmt = 'Unavailable',
    baseScenarioFmt = 'Unavailable',
    bearScenarioFmt = 'Unavailable',
    stressScenarioFmt = 'Unavailable',
    sectorRiskCount = 0,
    conflictCount = 0,
    recommendation = 'HOLD',
    confidencePct = null,
    limitationsCount = 0,
  } = context;

  const isBanking = Boolean(isBank);

  const buildSectionItems = () => {
    switch (sectionKey) {
      case 'market':
        return [
          {
            term: 'Market Capitalization',
            value: marketCapFormatted,
            meaning: 'Total public market value of all outstanding shares (Share Price × Total Shares).',
            whyMatters: 'Shows the company’s overall scale, institutional depth, and business maturity.',
            howToUnderstand:
              marketCapFormatted !== 'Unavailable'
                ? `${marketCapFormatted} places ${ticker || 'this stock'} in the ${marketCapCategory} segment, which typically carries deeper trading liquidity than smaller companies.`
                : 'Market capitalization was unavailable from the provider feed for this session.',
          },
          {
            term: 'Trading Volume',
            value: volumeFormatted,
            meaning: 'Total shares bought and sold during the latest recorded trading session.',
            whyMatters: 'Indicates how easily orders execute without sharply moving the price.',
            howToUnderstand:
              volumeFormatted !== 'Unavailable'
                ? `${volumeFormatted} traded shares reflects recent market participation; surging volume alongside price moves often signals institutional interest.`
                : 'Latest daily share volume was not reported by the market feed.',
          },
          {
            term: 'Beta',
            value: betaFormatted,
            meaning: 'Measures how sensitive the stock’s price swings have historically been relative to the broader market index (baseline 1.00).',
            whyMatters: 'Helps you anticipate whether the share price usually moves calmer or sharper than the index.',
            howToUnderstand:
              betaValue == null
                ? 'Beta was unavailable because sufficient benchmark covariance history was not reported.'
                : betaValue > 1.1
                ? `Beta of ${betaFormatted} means the stock has historically swung wider than the overall market.`
                : betaValue < 0.85
                ? `Beta of ${betaFormatted} means the stock has historically moved calmer than the broader market.`
                : `Beta of ${betaFormatted} indicates price swings roughly in line with the broader market index.`,
          },
          {
            term: '30-Day & 90-Day Returns',
            value: `${ret30d} / ${ret90d}`,
            meaning: 'Percentage price change over roughly the last 1 month (30D) and 3 months (90D).',
            whyMatters: 'Shows whether short-term price momentum is accelerating, fading, or reversing.',
            howToUnderstand:
              ret30d !== 'Unavailable' && ret90d !== 'Unavailable'
                ? `A 30D return of ${ret30d} compared against a 90D return of ${ret90d} reveals short-term pace relative to the broader quarter.`
                : 'Return percentages are only shown when sufficient historical closing bars exist.',
          },
          {
            term: 'Market Classification',
            value: marketCapCategory,
            meaning: 'Groups stocks by equity size (Large-Cap, Mid-Cap, or Small-Cap) within their exchange.',
            whyMatters: 'Different market tiers carry distinct growth expectations, volatility, and institutional coverage.',
            howToUnderstand:
              marketCapCategory !== 'Unavailable'
                ? `${marketCapCategory} companies generally offer established revenue lines compared with smaller speculative firms.`
                : 'Classification could not be determined without a valid market-cap figure.',
          },
          {
            term: 'Sector Positioning',
            value: sector !== 'Unavailable' ? `${sector} • ${industry}` : 'Unavailable',
            meaning: 'Identifies the primary economic sector and specialized industry where the business competes.',
            whyMatters: 'Profit margins, growth rates, and valuation multiples depend heavily on industry structure.',
            howToUnderstand:
              sector !== 'Unavailable'
                ? `Evaluate ${ticker || 'this stock'} only against companies inside ${sector} (${industry}), not unrelated industries.`
                : 'Sector metadata was unavailable from the company profile feed.',
          },
        ];

      case 'financials':
        return [
          {
            term: 'Trailing P/E',
            value: peFmt,
            meaning:
              peValue != null
                ? `How much investors pay (${currSymbol}${Number(peValue).toFixed(2)}) for every ${currSymbol}1 of the company’s past annual earnings.`
                : 'Compares share price to trailing 12-month earnings per share.',
            whyMatters: 'Helps compare a stock’s price tag against the profits it has already generated.',
            howToUnderstand:
              peValue != null
                ? `Compare ${peFmt} with similar ${isBanking ? 'banks' : 'sector peers'}; a higher P/E does not automatically mean a stock is overpriced.`
                : 'Unavailable indicates negative or missing trailing earnings rather than a zero multiple.',
          },
          {
            term: 'Forward P/E',
            value: forwardPeFmt,
            meaning: 'Compares today’s share price to analysts’ consensus earnings forecast for the next 12 months.',
            whyMatters: 'Shows whether the market expects profits to rise or cool ahead.',
            howToUnderstand:
              forwardPeValue != null && peValue != null
                ? Number(forwardPeValue) < Number(peValue)
                  ? `At ${forwardPeFmt} (below Trailing ${peFmt}), analysts expect earnings growth over the coming year.`
                  : `At ${forwardPeFmt} (above Trailing ${peFmt}), forecasts anticipate slightly slower near-term earnings.`
                : forwardPeValue != null
                ? `Compare ${forwardPeFmt} against peer forward estimates for expected valuation.`
                : 'Unavailable means forward analyst EPS estimates were not provided for this ticker.',
          },
          {
            term: 'P/B Ratio',
            value: pbFmt,
            meaning: 'Divides the share price by accounting book value (assets minus liabilities) per share.',
            whyMatters: isBanking
              ? 'Essential for banks because loan capacity and balance-sheet safety rest directly on equity capital.'
              : 'Shows the premium investors pay over net accounting asset value.',
            howToUnderstand:
              pbValue != null
                ? `At ${pbFmt}, evaluate Price-to-Book alongside ROE—stronger profitability typically justifies a higher P/B multiple.`
                : 'Unavailable means book equity per share was not reported by the data provider.',
          },
          {
            term: 'ROE (Return on Equity)',
            value: roeFmt,
            meaning: 'Percentage of net profit earned each year on shareholders’ equity capital.',
            whyMatters: 'Measures how efficiently management turns invested capital into profit.',
            howToUnderstand:
              roeValue != null
                ? `${roeFmt} ${Number(roeValue) >= 0.15 ? 'signals solid capital efficiency' : 'reflects moderate capital efficiency'}; check leverage so debt isn’t the sole driver.`
                : 'Unavailable occurs when net income or equity figures are missing, never zero efficiency.',
          },
          {
            term: 'Revenue Growth',
            value: revGrowthFmt,
            meaning: 'Year-over-year percentage change in total business revenue.',
            whyMatters: 'Confirms whether customer demand and business volume are expanding or shrinking.',
            howToUnderstand:
              revGrowthFmt !== 'Unavailable'
                ? `${revGrowthFmt} shows recent top-line pace; verify in Historical Statements that revenue growth also lifts Net Income.`
                : 'Unavailable indicates prior-period comparison figures were absent from the statement feed.',
          },
          {
            term: 'Net Profit Margin',
            value: marginFmt,
            meaning: 'Share of every revenue rupee or dollar retained as final profit after all expenses and taxes.',
            whyMatters: 'Demonstrates pricing power and operating discipline across market cycles.',
            howToUnderstand:
              marginFmt !== 'Unavailable'
                ? isBanking
                  ? `At ${marginFmt}, banking margins reflect net lending spread, fee income, and credit provisioning.`
                  : `At ${marginFmt}, compare margin durability directly against peers in the same industry.`
                : 'Unavailable means source profit margin was missing from the provider snapshot.',
          },
          {
            term: 'Free Cash Flow',
            value: fcfFmt,
            meaning:
              fcfFmt === 'Not Applicable'
                ? 'Operating cash flow minus capital spending—marked Not Applicable for banks because deposits and loans operate differently from industrial capex.'
                : 'Operating cash left over after maintaining and expanding physical or software assets.',
            whyMatters: isBanking
              ? 'For financial institutions, regulatory capital, ROE, and net profit matter far more than industrial FCF.'
              : 'Self-funded cash supports dividends, share buybacks, and debt reduction.',
            howToUnderstand:
              fcfFmt === 'Not Applicable'
                ? 'Do not penalize a bank for Not Applicable FCF—focus on ROE, P/B, and net earnings instead.'
                : fcfFmt !== 'Unavailable'
                ? `A figure of ${fcfFmt} shows net cash generation after capital investment.`
                : 'Unavailable means cash-flow line items were missing from the provider feed.',
          },
          {
            term: 'Debt-to-Equity',
            value: deFmt,
            meaning: 'Compares total borrowed debt to total shareholders’ equity.',
            whyMatters: 'Reveals financial leverage risk when borrowing costs rise or earnings dip.',
            howToUnderstand:
              deFmt !== 'Unavailable'
                ? isBanking
                  ? `Banks structurally operate with higher funding liabilities (${deFmt}); compare leverage strictly against peer banks.`
                  : `${deFmt} measures debt reliance—check alongside Total Cash to gauge net balance-sheet strength.`
                : 'Unavailable means total debt or equity reporting was incomplete—not zero debt.',
          },
          {
            term: 'Peer Comparison',
            value: peerCount > 0 ? `${peerCount} Peers` : 'Unavailable',
            meaning: 'Side-by-side table comparing the selected company’s P/E, P/B, and ROE against competitors.',
            whyMatters: 'Single ratios mean little in isolation; peer context shows relative value.',
            howToUnderstand:
              peerCount > 0
                ? 'Compare the highlighted Selected row directly against peers to see whether valuation trades at a discount or premium.'
                : 'Peer multiples were unavailable when comparable sector tickers lacked reported ratios.',
          },
          {
            term: 'Financial Health Score',
            value: healthScore,
            meaning: 'FinCrew composite 0–100 score summarizing profitability, solvency, cash flow, and growth quality.',
            whyMatters: 'Gives an instant health snapshot across all balance-sheet and income dimensions.',
            howToUnderstand:
              healthScore !== 'Unavailable'
                ? `A score of ${healthScore} blends multiple verified ratios into one quality check; inspect underlying cards for strengths or gaps.`
                : 'Score could not be computed due to missing underlying financial inputs.',
          },
        ];

      case 'technical':
        return [
          {
            term: 'SMA 50 & SMA 200',
            value: `${sma50Fmt} / ${sma200Fmt}`,
            meaning: 'Simple Moving Averages of closing prices over the past 50 trading days (~2.5 months) and 200 days (~10 months).',
            whyMatters: 'Smooths daily noise on the chart to reveal medium- and long-term trend direction.',
            howToUnderstand:
              sma50Fmt !== 'Unavailable' || sma200Fmt !== 'Unavailable'
                ? 'When share price stays above SMA 50 and SMA 200, buyers control the broader trend; trading below signals overhead resistance.'
                : 'Unavailable when price history is shorter than the 50- or 200-day window.',
          },
          {
            term: 'EMA (12 / 26 / 20 / 50)',
            value: `${ema12Fmt} / ${ema26Fmt}`,
            meaning: 'Exponential Moving Averages give extra weight to recent trading days so curves react faster than SMAs.',
            whyMatters: 'Helps spot emerging trend shifts earlier on interactive price charts.',
            howToUnderstand:
              ema12Fmt !== 'Unavailable'
                ? 'Toggle EMA Overlays above the price chart—rising shorter EMAs above longer ones confirm short-term momentum.'
                : 'Unavailable when historical bars are insufficient.',
          },
          {
            term: 'RSI (14-Day)',
            value: rsiFmt,
            meaning: 'Relative Strength Index (0–100 scale) measuring the speed of recent price gains versus declines.',
            whyMatters: 'Alerts you when rallies look stretched or selloffs appear exhausted.',
            howToUnderstand:
              rsiValue != null
                ? `RSI of ${rsiFmt}: above 70 is Overbought (pause risk), below 30 is Oversold (bounce watch), and 30–70 is Neutral momentum.`
                : 'Unavailable when fewer than 15 trading days exist in the feed.',
          },
          {
            term: 'MACD & Signal Line',
            value: `${macdFmt} / ${macdSignalFmt}`,
            meaning: 'Tracks the gap between 12-day and 26-day EMAs (MACD) against a 9-day Signal average and Histogram.',
            whyMatters: 'Shows whether upward or downward momentum is strengthening on the lower MACD chart.',
            howToUnderstand:
              macdFmt !== 'Unavailable' && macdSignalFmt !== 'Unavailable'
                ? `MACD (${macdFmt}) ${Number(macdFmt) >= Number(macdSignalFmt) ? 'above' : 'below'} Signal (${macdSignalFmt}) reflects ${Number(macdFmt) >= Number(macdSignalFmt) ? 'positive' : 'softening'} momentum.`
                : 'Unavailable due to insufficient historical bars.',
          },
          {
            term: 'Trading Volume',
            value: volumeFormatted,
            meaning: 'Daily share count displayed as bars below the main price chart.',
            whyMatters: 'Shows conviction behind breakouts or pullbacks—high volume confirms real participation.',
            howToUnderstand:
              'Watch for taller volume bars on rallies (accumulation) versus light volume on minor dips.',
          },
          {
            term: 'Golden Cross & Death Cross',
            value: goldenOrDeathCross || 'None flagged',
            meaning: 'A Golden Cross occurs when SMA 50 crosses above SMA 200; a Death Cross occurs when SMA 50 crosses below SMA 200.',
            whyMatters: 'Classic long-term trend regime signals monitored by institutional chartists.',
            howToUnderstand:
              goldenOrDeathCross
                ? `Active signal detected (${goldenOrDeathCross})—confirm alongside RSI and volume rather than acting on a lagging crossover alone.`
                : 'Neither long-term moving-average crossover is flagged in the current window.',
          },
          {
            term: 'Bullish, Bearish & Neutral Signals',
            value: `${trendDirection} • ${momentumState}`,
            meaning: 'Bullish leans upward, Bearish leans downward, and Neutral signals sideways consolidation or mixed charts.',
            whyMatters: 'Summarizes whether technical indicators align for trend continuation or caution.',
            howToUnderstand:
              `Current posture shows ${trendDirection} trend and ${momentumState} momentum; check dashed Support and Resistance lines on the price chart.`,
          },
        ];

      case 'sentiment':
        return [
          {
            term: 'Overall Sentiment & Score',
            value: `${sentimentLabel} (${sentimentScoreFmt})`,
            meaning: 'Summary news stance paired with an average polarity score between -1.00 (negative) and +1.00 (positive).',
            whyMatters: 'Gauges prevailing media narrative across the analysed headlines.',
            howToUnderstand:
              sentimentScore != null
                ? `Score ${sentimentScoreFmt} reflects ${sentimentLabel.toLowerCase()} tone; near-zero scores indicate balanced or mixed coverage.`
                : 'Sentiment polarity could not be scored because no readable articles were returned.',
          },
          {
            term: 'Positive & Negative Articles',
            value: `${posCount} Pos / ${negCount} Neg (${sampleSize} total)`,
            meaning: `Count of analysed publications classified as positive (${posCount}), negative (${negCount}), or neutral (${neutralCount}).`,
            whyMatters: 'Shows whether media tone is one-sided or split between opposing stories.',
            howToUnderstand:
              posCount > 0 && negCount > 0
                ? 'Having both positive and negative articles explains why the net score moderates toward neutral.'
                : 'Reflects consensus tone within the available headline sample.',
          },
          {
            term: 'Positive & Negative Catalysts',
            value: `${posCatalystCount} Positive / ${negCatalystCount} Negative`,
            meaning: 'Specific operational tailwinds (earnings beats, expansion) and headline risks (macro, regulation) extracted from news.',
            whyMatters: 'Explains the real-world events driving positive or negative coverage.',
            howToUnderstand:
              'Assess whether flagged catalysts impact multi-year earnings or only short-term headlines.',
          },
          {
            term: 'Corporate Events & Upcoming Earnings',
            value: `${eventCount} Events • Earnings: ${upcomingEarnings}`,
            meaning: 'Flags earnings releases, M&A, regulatory items, and the next scheduled earnings date.',
            whyMatters: 'Scheduled corporate events often drive higher short-term share-price swings.',
            howToUnderstand:
              upcomingEarnings !== 'Unavailable'
                ? `Next earnings window (${upcomingEarnings}) is a key date to verify fundamental follow-through.`
                : 'Check clickable article links below to read primary event details directly.',
          },
          {
            term: 'Conflicting News Signals',
            value: conflictingNews ? 'Detected' : 'None Flagged',
            meaning: 'Alerts you when bullish operational headlines coexist with bearish market or macro reports.',
            whyMatters: 'Prevents mistaking an average neutral score for a lack of news debate.',
            howToUnderstand:
              conflictingNews
                ? 'Review both positive and negative catalysts side by side—press consensus is divided.'
                : 'Available headlines point largely in a consistent direction.',
          },
        ];

      case 'risk':
        return [
          {
            term: 'Risk Classification & Severity Score',
            value: `${riskLevel} (${riskScoreFmt})`,
            meaning: 'Overall risk tier paired with a 0–10 severity score combining volatility, drawdown depth, leverage, and conflicts.',
            whyMatters: 'Quantifies overall downside risk before deciding position size.',
            howToUnderstand:
              riskScore != null
                ? `At ${riskScoreFmt} (${riskLevel}): <3.5 signals lower risk, 3.5–6.5 moderate risk, and >6.5 elevated risk.`
                : 'Risk score unavailable due to missing historical return inputs.',
          },
          {
            term: 'Annualized Volatility',
            value: volatilityFmt,
            meaning: 'Statistical standard deviation of past daily returns scaled to a full ~252-day trading year.',
            whyMatters: 'Measures observed historical price choppiness—larger percentages mean wider daily swings.',
            howToUnderstand:
              volatilityFmt !== 'Unavailable'
                ? `${volatilityFmt} is an observed historical measurement from past prices; blue chips often sit near 15–25%.`
                : 'Historical volatility was unavailable without sufficient trading bars.',
          },
          {
            term: 'Maximum Drawdown',
            value: drawdownFmt,
            meaning: 'Steepest historical peak-to-trough percentage drop observed across the analysed period.',
            whyMatters: 'Shows worst historical downside pain already experienced by past shareholders.',
            howToUnderstand:
              drawdownFmt !== 'Unavailable'
                ? `At ${drawdownFmt}, ensure you could hold calmly through a similar historical decline—this measures past history, not a future cap.`
                : 'Unavailable when price history was insufficient.',
          },
          {
            term: 'Base, Bearish & Severe Stress Cases',
            value: `Base: ${baseScenarioFmt}`,
            meaning: 'Three hypothetical 12-month sensitivity paths (Base, Bearish, Severe Stress) modeled from volatility and agent inputs.',
            whyMatters: 'Illustrates potential downside ranges alongside expected returns.',
            howToUnderstand:
              `Unlike historical volatility, scenarios (Bear: ${bearScenarioFmt}; Stress: ${stressScenarioFmt}) are hypothetical simulations, not guaranteed future prices.`,
          },
          {
            term: 'Sector-Specific Risks & Cross-Agent Conflicts',
            value: `${sectorRiskCount} Sector • ${conflictCount} Conflicts`,
            meaning: 'Industry-specific structural exposures paired with disagreements detected between FinCrew’s five specialists.',
            whyMatters: 'Captures qualitative hazards that pure price history can miss.',
            howToUnderstand:
              conflictCount > 0
                ? `${conflictCount} flagged conflict(s) mean specialists disagree (for example, strong financials vs weak momentum)—apply extra caution.`
                : 'No cross-agent conflicts were flagged, though sector risks still warrant monitoring.',
          },
        ];

      default: // overview
        return [
          {
            term: 'Investment Thesis',
            meaning: 'Core two-to-three sentence summary capturing why the stock is rated as presented for a 12-month horizon.',
            whyMatters: 'Provides immediate clarity on the central investment argument.',
            howToUnderstand: 'Verify that the primary growth drivers and risks make sense for your goals.',
          },
          {
            term: 'AI Executive Summary & Committee Interpretation',
            meaning: 'Structured narrative synthesized strictly from the five specialists’ verified data and calculated metrics.',
            whyMatters: 'Connects valuation, chart posture, news sentiment, and risk into one cohesive story.',
            howToUnderstand: 'Use this synthesis to see how different specialists support or temper the overall rating.',
          },
          {
            term: 'Recommendation & Confidence Score',
            value: confidencePct != null ? `${recommendation} (${confidencePct}%)` : recommendation,
            meaning: 'Committee stance paired with a confidence percentage measuring signal alignment and data completeness.',
            whyMatters: 'Distinguishes high-consensus ideas from divided verdicts.',
            howToUnderstand:
              confidencePct != null
                ? `${recommendation} with ${confidencePct}% confidence indicates degree of agreement across agents, not a return guarantee.`
                : 'Check individual agent tabs to review supporting evidence.',
          },
          {
            term: 'Consolidated Specialist Findings',
            meaning: 'Six numbered cards summarizing Market, Financials, Technical, Sentiment, Risk, and Supervisor Conflict review.',
            whyMatters: 'Lets you compare every pillar in one view before drilling into individual tabs.',
            howToUnderstand: 'Look for alignment or tension across the six pillars.',
          },
          {
            term: 'SWOT Analysis',
            meaning: '2×2 breakdown of Strengths, Weaknesses, Opportunities, and Threats derived from verified dossier evidence.',
            whyMatters: 'Balances upside catalysts against internal weaknesses and external threats.',
            howToUnderstand: 'Weigh Strengths directly against Threats to test durability of the investment thesis.',
          },
          {
            term: 'Data Limitations',
            value: `${limitationsCount} logged`,
            meaning: 'Transparent log of missing provider metrics, unconfirmed filings, or conflicting signals found during analysis.',
            whyMatters: 'Protects against hidden blind spots—FinCrew never fabricates missing financial data.',
            howToUnderstand: 'Review Supporting Sources and Report Provenance at the bottom of Company Overview for full disclosures.',
          },
        ];
    }
  };

  const items = buildSectionItems();

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/35 backdrop-blur-[2px] animate-fadeIn"
      role="dialog"
      aria-modal="true"
      aria-label={meta.label}
      onClick={onClose}
    >
      <div
        className="w-[600px] max-w-[90vw] max-h-[70vh] min-h-[260px] bg-white rounded-2xl shadow-[0_24px_60px_-15px_rgba(15,23,42,0.22)] border border-gray-200 flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Compact Light Header using FinCrew Charcoal, Lime & Neutral Palette */}
        <div className="px-4 sm:px-5 py-3.5 bg-[#F8FAFC] border-b border-gray-200/80 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-[#f4fce8] border border-[#9bd946]/70 text-[#1f4631] flex items-center justify-center shrink-0">
              <SectionIcon className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-sm sm:text-[15px] font-black text-[#111318] tracking-tight leading-tight">
                  {meta.label}
                </h3>
                {ticker && (
                  <span className="px-2 py-0.5 rounded-full bg-[#C5F500]/45 border border-[#9bd946]/70 text-[10px] font-black text-[#111318]">
                    {ticker}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-gray-500 font-medium truncate mt-0.5">
                {meta.subtitle}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close guide"
            className="p-1.5 rounded-full hover:bg-gray-200/75 text-gray-500 hover:text-[#111318] transition cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Scrollable Modal Body */}
        <div className="flex-1 overflow-y-auto px-4 sm:px-5 py-3.5 space-y-2.5">
          {sectionKey === 'financials' && (
            <div
              className={`p-2.5 rounded-xl border text-[11px] leading-snug ${
                isBanking
                  ? 'bg-[#f4fce8] border-[#9bd946]/60 text-[#1f4631]'
                  : 'bg-slate-50 border-slate-200 text-gray-700'
              }`}
            >
              <strong className="text-[#111318]">
                {isBanking ? 'Banking Sector Accounting Active: ' : 'Sector Accounting Note: '}
              </strong>
              Banks earn interest spreads rather than selling physical goods, so Gross Margin, EBITDA, and industrial Free Cash Flow are marked <strong>Not Applicable</strong>; rely on P/B, ROE, and Net Margin instead.
            </div>
          )}

          {sectionKey === 'sentiment' && (
            <div className="p-2.5 rounded-xl bg-amber-50/75 border border-amber-200/80 text-[11px] text-amber-950 leading-snug">
              <strong>Important:</strong> Sentiment reflects only the analysed financial news sample—positive or negative media tone is not a guaranteed predictor of future share prices.
            </div>
          )}

          {sectionKey === 'risk' && (
            <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-gray-700 leading-snug">
              <strong className="text-[#111318]">Historical vs. Modeled Risk: </strong>
              <strong>Annualized Volatility</strong> and <strong>Max Drawdown</strong> measure observed past price swings, while <strong>Base, Bearish &amp; Severe Stress Cases</strong> are hypothetical forward sensitivity simulations.
            </div>
          )}

          {items.map((item) => (
            <GuideItem
              key={item.term}
              term={item.term}
              value={item.value}
              meaning={item.meaning}
              whyMatters={item.whyMatters}
              howToUnderstand={item.howToUnderstand}
            />
          ))}
        </div>

        {/* Minimal Footer */}
        <div className="px-4 sm:px-5 py-2.5 bg-[#F8FAFC] border-t border-gray-200/70 flex items-center justify-between gap-2 text-[11px] text-gray-500 shrink-0">
          <span className="inline-flex items-center gap-1.5">
            <HelpCircle className="w-3.5 h-3.5 text-[#1f4631]" />
            <span>Content updates automatically for the active tab</span>
          </span>
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1 rounded-full bg-white hover:bg-gray-100 border border-gray-200 text-[#111318] font-bold text-[11px] cursor-pointer transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
