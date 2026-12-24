import React, { useState } from 'react';
import {
  Building2,
  BarChart3,
  TrendingUp,
  Newspaper,
  ShieldAlert,
  Scale,
  Link2,
  AlertOctagon,
  Clock,
  Sparkles,
  ExternalLink,
  ChevronDown,
  ChevronRight,
  Search,
  Copy,
  Check
} from 'lucide-react';

const SECTION_ICONS = {
  1: Building2,
  2: BarChart3,
  3: TrendingUp,
  4: Newspaper,
  5: ShieldAlert,
  6: Scale,
  7: Link2,
  8: AlertOctagon,
};

export const StructuredReportViewer = ({ content, agentData = null, previousReport = null }) => {
  const [typeFilter, setTypeFilter] = useState('all'); // 'all' | 'factual' | 'calculated' | 'ai'
  const [collapsedSections, setCollapsedSections] = useState({});
  const [searchQuery, setSearchQuery] = useState('');
  const [copiedSummary, setCopiedSummary] = useState(false);

  if (!content) return null;

  const handleCopySummary = () => {
    const lines = [];
    if (agentData) {
      lines.push(`Fundamental Health: ${agentData.fundamental?.verdict || 'N/A'}`);
      lines.push(`Technical Trend: ${agentData.technical?.trend_verdict || 'N/A'}`);
      lines.push(`News Sentiment: ${agentData.news?.overall_sentiment || 'N/A'} (${agentData.news?.sentiment_score ?? 50}/100)`);
      lines.push(`Risk Rating: ${agentData.risk?.overall_risk_level || 'N/A'}`);
      if (agentData.risk?.drawdown_and_profit?.max_drawdown_pct != null) {
        lines.push(`1Y Max Drawdown: ${agentData.risk.drawdown_and_profit.max_drawdown_pct}% | Max Profit: +${agentData.risk.drawdown_and_profit.max_profit_pct}%`);
      }
    }
    const text = lines.length > 0 ? lines.join('\n') : content.slice(0, 600);
    navigator.clipboard?.writeText(text).then(() => {
      setCopiedSummary(true);
      setTimeout(() => setCopiedSummary(false), 1800);
    }).catch(() => {});
  };

  const toggleSection = (num) => {
    setCollapsedSections((prev) => ({ ...prev, [num]: !prev[num] }));
  };

  const toggleAllSections = (collapse) => {
    const next = {};
    [1, 2, 3, 4, 5, 6, 7, 8].forEach((n) => { next[n] = collapse; });
    setCollapsedSections(next);
  };

  const anyExpanded = [1, 2, 3, 4, 5, 6, 7, 8].some((n) => !collapsedSections[n]);

  const renderSectionChart = (secNum) => {
    if (!agentData) return null;

    // Section 2: Fundamental Revenue & Net Income Multi-Year Bar Chart
    if (secNum === 2 && agentData.fundamental?.revenue_earnings?.multi_year_chart?.length) {
      const bars = agentData.fundamental.revenue_earnings.multi_year_chart;
      const margins = agentData.fundamental.profitability_margins || {};
      const maxVal = Math.max(1, ...bars.map((b) => Math.max(Number(b.revenue) || 0, Number(b.net_income) || 0)));
      const marginBars = [
        { label: 'Gross Margin', val: margins.gross_margin_pct },
        { label: 'Operating Margin', val: margins.operating_margin_pct },
        { label: 'Net Margin', val: margins.net_margin_pct },
        { label: 'ROE', val: margins.roe_pct },
      ].filter((m) => m.val != null && !Number.isNaN(Number(m.val)));

      return (
        <div data-report-chart="sec-2" className="mt-3 p-4 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
            <div>
              <span className="font-semibold text-cyan-300 text-xs">Revenue &amp; Net Income Trajectory (Annual)</span>
              <p className="text-[10px] text-slate-400 mt-0.5">
                Compares total yearly Revenue (cyan) against bottom-line Net Income (green) and profitability margins.
              </p>
            </div>
            <div className="flex gap-3 font-mono text-[10px]">
              <span className="px-2 py-0.5 rounded bg-cyan-500/10 text-cyan-300 border border-cyan-500/30">■ Revenue</span>
              <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-300 border border-emerald-500/30">■ Net Income</span>
            </div>
          </div>
          <div className="flex items-end justify-around gap-3 h-32 pt-4 border-b border-[#1c2533]">
            {bars.map((b, i) => {
              const revH = Math.max(10, Math.round(((Number(b.revenue) || 0) / maxVal) * 86));
              const niH = Math.max(8, Math.round((Math.max(0, Number(b.net_income) || 0) / maxVal) * 86));
              return (
                <div key={i} className="flex flex-col items-center gap-1">
                  <div className="flex items-end gap-1.5">
                    <div className="flex flex-col items-center">
                      <span className="text-[9px] font-mono text-cyan-300 mb-0.5">{b.revenue_formatted}</span>
                      <div className="w-5 rounded-t bg-cyan-500" style={{ height: `${revH}px` }} title={`Revenue: ${b.revenue_formatted}`} />
                    </div>
                    <div className="flex flex-col items-center">
                      <span className="text-[9px] font-mono text-emerald-300 mb-0.5">{b.net_income_formatted}</span>
                      <div className="w-5 rounded-t bg-emerald-500" style={{ height: `${niH}px` }} title={`Net Income: ${b.net_income_formatted}`} />
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-slate-300">{b.year}</span>
                </div>
              );
            })}
          </div>
          {marginBars.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
              {marginBars.map((m) => (
                <div key={m.label} className="bg-[#0b1018] border border-[#1a2332] rounded-lg p-2">
                  <div className="flex justify-between text-[10px] text-slate-400 mb-1">
                    <span>{m.label}</span>
                    <span className="font-mono text-cyan-300">{Number(m.val).toFixed(1)}%</span>
                  </div>
                  <div className="w-full h-1.5 rounded-full bg-[#141c28] overflow-hidden">
                    <div
                      className="h-full bg-cyan-500 rounded-full"
                      style={{ width: `${Math.min(100, Math.max(4, Math.abs(Number(m.val))))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
          {(() => {
            const peerRows =
              agentData.fundamental?.peer_comparison?.comparison_table ||
              agentData.fundamental?.peer_comparison?.metrics ||
              [];
            if (!Array.isArray(peerRows) || peerRows.length === 0) return null;
            const peerName = agentData.fundamental?.peer_comparison?.selected_peer || 'Peer';
            return (
              <div className="pt-2 border-t border-[#1a2332] overflow-x-auto">
                <div className="text-[10px] font-semibold text-slate-400 mb-1.5">
                  Benchmark Peer Comparison (vs. {peerName})
                </div>
                <table className="w-full text-left text-[10px] border-collapse">
                  <thead className="text-slate-400 border-b border-[#1c2533]">
                    <tr>
                      <th className="py-1 pr-2 font-semibold">Metric</th>
                      <th className="py-1 px-2 font-semibold text-cyan-300">Company</th>
                      <th className="py-1 px-2 font-semibold text-purple-300">{peerName}</th>
                      <th className="py-1 pl-2 font-semibold text-right">Standing</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#141c28] font-mono">
                    {peerRows.slice(0, 5).map((r, ri) => (
                      <tr key={ri}>
                        <td className="py-1 pr-2 text-slate-300 font-sans">{r.metric || r.label || r.name || '-'}</td>
                        <td className="py-1 px-2 text-cyan-200">{r.target_val ?? r.company_value ?? r.company ?? r.primary ?? '-'}</td>
                        <td className="py-1 px-2 text-purple-200">{r.peer_val ?? r.peer_value ?? r.peer ?? '-'}</td>
                        <td className="py-1 pl-2 text-right font-sans text-slate-300">{r.standing || '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })()}
        </div>
      );
    }

    // Section 3: Technical Past vs ML-Predicted Future Line Chart
    if (secNum === 3 && agentData.technical?.ml_forecast?.past_series?.length && agentData.technical?.ml_forecast?.future_series?.length) {
      const fc = agentData.technical.ml_forecast;
      const past = fc.past_series;
      const fut = fc.future_series;
      const W = 1040, H = 190, padL = 48, padR = 16, padT = 18, padB = 22;
      const uw = W - padL - padR, uh = H - padT - padB, midX = padL + uw * 0.5;
      let minV = Infinity, maxV = -Infinity;
      past.forEach((p) => { if (p.close < minV) minV = p.close; if (p.close > maxV) maxV = p.close; });
      fut.forEach((f) => { if (f.predicted_close < minV) minV = f.predicted_close; if (f.predicted_close > maxV) maxV = f.predicted_close; });
      const pad = (maxV - minV) * 0.1 || 1;
      minV -= pad; maxV += pad;
      const yFor = (v) => padT + uh - ((v - minV) / (maxV - minV || 1)) * uh;
      const pCoords = past.map((p, i) => `${(padL + (i / Math.max(1, past.length - 1)) * (uw * 0.5)).toFixed(1)},${yFor(p.close).toFixed(1)}`).join(' ');
      const anchor = `${midX.toFixed(1)},${yFor(fc.current_price).toFixed(1)}`;
      const fCoords = [anchor].concat(fut.map((f, i) => `${(midX + ((i + 1) / fut.length) * (uw * 0.5)).toFixed(1)},${yFor(f.predicted_close).toFixed(1)}`)).join(' ');
      const futCol = (fc.predicted_change_pct || 0) >= 0 ? '#10b981' : '#f43f5e';
      return (
        <div data-report-chart="sec-3" className="mt-3 p-4 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-2">
          <div className="flex flex-wrap justify-between items-start gap-2 text-[11px] text-slate-400">
            <div>
              <span className="font-semibold text-purple-300 text-xs">Technical Price Trajectory &amp; ML Horizon ({fc.horizon_label})</span>
              <p className="text-[10px] text-slate-400 mt-0.5">
                Left (solid blue) shows recent historical closing prices; Right (dashed) shows the ML-projected path after TODAY.
              </p>
            </div>
            <div className="flex items-center gap-2 font-mono text-[10px]">
              <span className="px-2 py-0.5 rounded bg-sky-500/10 text-sky-300 border border-sky-500/30">━ Past</span>
              <span className="px-2 py-0.5 rounded bg-purple-500/10 text-purple-300 border border-purple-500/30">┄ ML Target: {fc.predicted_end_price} ({fc.predicted_change_pct >= 0 ? '+' : ''}{fc.predicted_change_pct}%)</span>
            </div>
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto bg-[#06090e] rounded-lg border border-[#141c28]">
            <rect x={midX} y={padT} width={uw * 0.5} height={uh} fill="#a855f7" opacity="0.05" />
            <line x1={padL} y1={yFor((maxV + minV) / 2)} x2={W - padR} y2={yFor((maxV + minV) / 2)} stroke="#1e293b" strokeDasharray="3 3" strokeWidth="1" />
            <line x1={midX} y1={padT} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="4 3" strokeWidth="1.2" />
            <text x={padL - 6} y={yFor(maxV) + 3} textAnchor="end" fill="#94a3b8" fontSize="9" fontFamily="monospace">{maxV.toFixed(0)}</text>
            <text x={padL - 6} y={yFor((maxV + minV) / 2) + 3} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">{((maxV + minV) / 2).toFixed(0)}</text>
            <text x={padL - 6} y={yFor(minV) + 3} textAnchor="end" fill="#94a3b8" fontSize="9" fontFamily="monospace">{minV.toFixed(0)}</text>
            <polyline fill="none" stroke="#38bdf8" strokeWidth="2.1" points={pCoords} />
            <polyline fill="none" stroke={futCol} strokeWidth="2.1" strokeDasharray="5 3" points={fCoords} />
            <circle cx={midX} cy={yFor(fc.current_price)} r="3.5" fill="#facc15" />
            <circle cx={W - padR} cy={yFor(fut[fut.length - 1].predicted_close)} r="3.5" fill={futCol} />
            <text x={padL} y={H - 5} fill="#94a3b8" fontSize="9" fontFamily="monospace">{past[0].date}</text>
            <text x={midX} y={H - 5} textAnchor="middle" fill="#facc15" fontSize="9" fontFamily="monospace" fontWeight="bold">TODAY ({fc.current_price})</text>
            <text x={W - padR} y={H - 5} textAnchor="end" fill="#c084fc" fontSize="9" fontFamily="monospace">{fut[fut.length - 1].date}</text>
          </svg>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1 text-[10px]">
            {[
              { label: 'SMA-50', val: agentData.technical?.moving_averages?.sma_50 },
              { label: 'EMA-26', val: agentData.technical?.moving_averages?.ema_26 },
              { label: 'RSI-14', val: agentData.technical?.oscillators?.rsi_14 },
              { label: 'MACD', val: agentData.technical?.oscillators?.macd_line },
              { label: '20D Vol', val: agentData.technical?.volatility?.volatility_20d_pct != null ? `${agentData.technical.volatility.volatility_20d_pct}%` : null },
            ].map((tile) => (
              <div key={tile.label} className="bg-[#0b1018] border border-[#1a2332] rounded-lg px-2.5 py-1.5">
                <div className="text-slate-400">{tile.label}</div>
                <div className="font-mono font-bold text-slate-200 mt-0.5">{tile.val ?? 'N/A'}</div>
              </div>
            ))}
          </div>
        </div>
      );
    }

    // Section 4: News Sentiment Mix Bar & Corporate Events
    if (secNum === 4 && agentData.news?.sentiment_breakdown) {
      const sb = agentData.news.sentiment_breakdown;
      const tot = Math.max(1, agentData.news.total_articles || (sb.positive + sb.neutral + sb.negative));
      const pPct = Math.round((sb.positive / tot) * 100);
      const nPct = Math.round((sb.neutral / tot) * 100);
      const negPct = Math.max(0, 100 - pPct - nPct);
      const events = Object.entries(agentData.news.event_breakdown || {}).slice(0, 4);
      return (
        <div data-report-chart="sec-4" className="mt-3 p-4 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-2.5">
          <div className="flex flex-wrap justify-between items-start gap-2 text-[11px]">
            <div>
              <span className="font-semibold text-emerald-300 text-xs">News Sentiment Mix ({tot} Permitted Articles)</span>
              <p className="text-[10px] text-slate-400 mt-0.5">
                Shows the share of Positive (green), Neutral (amber), and Negative (red) headlines plus detected corporate event counts.
              </p>
            </div>
            <span className="font-mono text-[10px] text-slate-300">
              Pos: {sb.positive} ({pPct}%) | Neu: {sb.neutral} ({nPct}%) | Neg: {sb.negative} ({negPct}%)
            </span>
          </div>
          <div className="w-full h-3.5 rounded-full bg-[#141c28] overflow-hidden flex">
            {pPct > 0 && <div className="bg-emerald-500 h-full" style={{ width: `${pPct}%` }} title={`Positive: ${pPct}%`} />}
            {nPct > 0 && <div className="bg-amber-400 h-full" style={{ width: `${nPct}%` }} title={`Neutral: ${nPct}%`} />}
            {negPct > 0 && <div className="bg-red-500 h-full" style={{ width: `${negPct}%` }} title={`Negative: ${negPct}%`} />}
          </div>
          {events.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
              {events.map(([evName, evCount]) => (
                <div key={evName} className="bg-[#0b1018] border border-[#1a2332] rounded-lg px-3 py-2 flex items-center justify-between gap-2 text-[10px] leading-normal">
                  <span className="text-slate-200 leading-normal">{evName}</span>
                  <span className="font-mono font-bold text-emerald-300 shrink-0">{evCount}</span>
                </div>
              ))}
            </div>
          )}
          {agentData.news?.articles?.length > 0 && (
            <div className="pt-2 border-t border-[#1a2332] overflow-x-auto">
              <div className="text-[10px] font-semibold text-slate-400 mb-1.5">Top Timestamped News Sources</div>
              <table className="w-full text-left text-[10px] border-collapse">
                <thead className="text-slate-400 border-b border-[#1c2533]">
                  <tr>
                    <th className="py-1.5 pr-2 font-semibold">Headline</th>
                    <th className="py-1.5 px-2 font-semibold">Sentiment</th>
                    <th className="py-1.5 px-2 font-semibold">Publisher</th>
                    <th className="py-1.5 px-2 font-semibold">Date (UTC)</th>
                    <th className="py-1.5 pl-2 font-semibold text-right">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#141c28]">
                  {agentData.news.articles.slice(0, 5).map((art, i) => {
                    const sCol = art.sentiment === 'positive'
                      ? 'text-emerald-300 bg-emerald-500/15'
                      : art.sentiment === 'negative'
                      ? 'text-red-300 bg-red-500/15'
                      : 'text-amber-300 bg-amber-500/15';
                    return (
                      <tr key={i} className="hover:bg-[#0d141f]">
                        <td className="py-1.5 pr-2 text-slate-200 max-w-[260px] truncate" title={art.title}>{art.title}</td>
                        <td className="py-1.5 px-2">
                          <span className={`px-1.5 py-0.5 rounded capitalize font-semibold ${sCol}`}>{art.sentiment || 'neutral'}</span>
                        </td>
                        <td className="py-1.5 px-2 text-slate-400 whitespace-nowrap">{art.publisher || 'Media'}</td>
                        <td className="py-1.5 px-2 text-slate-400 font-mono whitespace-nowrap">{art.published_at || '-'}</td>
                        <td className="py-1.5 pl-2 text-right whitespace-nowrap">
                          {art.link ? (
                            <a href={art.link} target="_blank" rel="noreferrer" className="text-cyan-400 hover:text-cyan-300 inline-flex items-center gap-0.5">
                              Link <ExternalLink className="w-2.5 h-2.5" />
                            </a>
                          ) : '-'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      );
    }

    // Section 5: Risk Drawdown + Alternative Scenarios Charts
    if (secNum === 5 && agentData.risk?.drawdown_chart_series?.length) {
      const ddS = agentData.risk.drawdown_chart_series;
      const scen = agentData.risk.alternative_scenarios || {};
      const W = 1040, H = 190, padL = 48, padR = 16, padT = 18, padB = 22;
      const uw = W - padL - padR, uh = H - padT - padB;
      let minV = -5, maxV = 5;
      ddS.forEach((p) => {
        if (p.drawdown_pct < minV) minV = p.drawdown_pct;
        if (p.cumulative_return_pct > maxV) maxV = p.cumulative_return_pct;
        if (p.cumulative_return_pct < minV) minV = p.cumulative_return_pct;
      });
      const yFor = (v) => padT + uh - ((v - minV) / (maxV - minV || 1)) * uh;
      const xFor = (i) => padL + (i / Math.max(1, ddS.length - 1)) * uw;
      const ddPts = ddS.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.drawdown_pct).toFixed(1)}`).join(' ');
      const cumPts = ddS.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.cumulative_return_pct).toFixed(1)}`).join(' ');

      // Alternative Scenarios mini chart
      let scenSvg = null;
      if (scen.past_series?.length && scen.high_series?.length) {
        const past = scen.past_series;
        const highS = scen.high_series;
        const mixS = scen.mixed_series;
        const lowS = scen.low_series;
        const midX = padL + uw * 0.5;
        let sMin = Infinity, sMax = -Infinity;
        [...past, ...highS, ...mixS, ...lowS].forEach((p) => {
          if (p.close < sMin) sMin = p.close;
          if (p.close > sMax) sMax = p.close;
        });
        const sPad = (sMax - sMin) * 0.1 || 1;
        sMin -= sPad; sMax += sPad;
        const syFor = (v) => padT + uh - ((v - sMin) / (sMax - sMin || 1)) * uh;
        const sPast = past.map((p, i) => `${(padL + (i / Math.max(1, past.length - 1)) * (uw * 0.5)).toFixed(1)},${syFor(p.close).toFixed(1)}`).join(' ');
        const sAnc = `${midX.toFixed(1)},${syFor(scen.current_price).toFixed(1)}`;
        const toSFut = (arr) => [sAnc].concat(arr.map((f, i) => `${(midX + ((i + 1) / arr.length) * (uw * 0.5)).toFixed(1)},${syFor(f.close).toFixed(1)}`)).join(' ');
        scenSvg = (
          <div className="pt-3 border-t border-[#1a2332] space-y-1.5">
            <div className="flex flex-wrap justify-between items-start gap-2 text-[11px] text-slate-400">
              <div>
                <span className="font-semibold text-purple-300 text-xs">Alternative Scenarios ({scen.horizon_label} Horizon)</span>
                <p className="text-[10px] text-slate-400 mt-0.5">
                  Projects optimistic (High), baseline (Mixed), and downside (Low) price paths after TODAY based on historical volatility.
                </p>
              </div>
              <span className="font-mono text-[10px] text-slate-300">
                High {scen.summary?.high?.change_pct >= 0 ? '+' : ''}{scen.summary?.high?.change_pct}% | Mixed {scen.summary?.mixed?.change_pct >= 0 ? '+' : ''}{scen.summary?.mixed?.change_pct}% | Low {scen.summary?.low?.change_pct}%
              </span>
            </div>
            <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto bg-[#06090e] rounded-lg border border-[#141c28]">
              <rect x={midX} y={padT} width={uw * 0.5} height={uh} fill="#a855f7" opacity="0.05" />
              <line x1={midX} y1={padT} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="4 3" strokeWidth="1.2" />
              <text x={padL - 6} y={syFor(sMax) + 3} textAnchor="end" fill="#94a3b8" fontSize="9" fontFamily="monospace">{sMax.toFixed(0)}</text>
              <text x={padL - 6} y={syFor(sMin) + 3} textAnchor="end" fill="#94a3b8" fontSize="9" fontFamily="monospace">{sMin.toFixed(0)}</text>
              <polyline fill="none" stroke="#38bdf8" strokeWidth="2.1" points={sPast} />
              <polyline fill="none" stroke="#10b981" strokeWidth="1.9" strokeDasharray="5 3" points={toSFut(highS)} />
              <polyline fill="none" stroke="#f59e0b" strokeWidth="1.9" strokeDasharray="5 3" points={toSFut(mixS)} />
              <polyline fill="none" stroke="#ef4444" strokeWidth="1.9" strokeDasharray="5 3" points={toSFut(lowS)} />
              <text x={padL} y={H - 5} fill="#94a3b8" fontSize="9" fontFamily="monospace">{past[0].date}</text>
              <text x={midX} y={H - 5} textAnchor="middle" fill="#facc15" fontSize="9" fontFamily="monospace" fontWeight="bold">TODAY</text>
              <text x={W - padR} y={H - 5} textAnchor="end" fill="#c084fc" fontSize="9" fontFamily="monospace">{highS[highS.length - 1].date}</text>
            </svg>
            {scen.duration_reason && (
              <p className="text-[10px] text-slate-400 italic pt-0.5">
                {scen.duration_reason}
              </p>
            )}
          </div>
        );
      }

      return (
        <div data-report-chart="sec-5" className="mt-3 p-4 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-3">
          <div className="flex flex-wrap justify-between items-start gap-2 text-[11px] text-slate-400">
            <div>
              <span className="font-semibold text-red-300 text-xs">1-Year Cumulative Profit vs. Maximum Drawdown</span>
              <p className="text-[10px] text-slate-400 mt-0.5">
                Green tracks 1-year cumulative return; Red tracks peak-to-trough percentage drops below 0%.
              </p>
            </div>
            <span className="font-mono text-[10px] text-slate-300">
              Max Drawdown: {agentData.risk.drawdown_and_profit?.max_drawdown_pct}% | Max Profit: +{agentData.risk.drawdown_and_profit?.max_profit_pct}%
            </span>
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto bg-[#06090e] rounded-lg border border-[#141c28]">
            <line x1={padL} y1={yFor(0)} x2={W - padR} y2={yFor(0)} stroke="#475569" strokeWidth="1.2" />
            <text x={padL - 6} y={yFor(maxV) + 3} textAnchor="end" fill="#94a3b8" fontSize="9" fontFamily="monospace">+{maxV.toFixed(0)}%</text>
            <text x={padL - 6} y={yFor(0) + 3} textAnchor="end" fill="#cbd5e1" fontSize="9" fontFamily="monospace">0%</text>
            <text x={padL - 6} y={yFor(minV) + 3} textAnchor="end" fill="#94a3b8" fontSize="9" fontFamily="monospace">{minV.toFixed(0)}%</text>
            <polyline fill="none" stroke="#ef4444" strokeWidth="1.9" points={ddPts} />
            <polyline fill="none" stroke="#10b981" strokeWidth="2.1" points={cumPts} />
            <text x={padL} y={H - 5} fill="#94a3b8" fontSize="9" fontFamily="monospace">{ddS[0].date}</text>
            <text x={W - padR} y={H - 5} textAnchor="end" fill="#94a3b8" fontSize="9" fontFamily="monospace">{ddS[ddS.length - 1].date}</text>
          </svg>
          {scenSvg}
        </div>
      );
    }

    return null;
  };

  // Split content by markdown section headings (### X.)
  const rawSections = content.split(/(?=### \d+\.)/);

  const renderBadge = (tag) => {
    const t = tag.toUpperCase();
    if (t.includes('FACTUAL') || t.includes('CALCULATED')) {
      return null;
    }
    if (t.includes('COMING SOON') || t.includes('SCHEDULED')) {
      return (
        <span key={tag} className="text-[10px] font-bold px-2 py-0.5 rounded-md bg-purple-500/15 text-purple-300 border border-purple-500/30">
          COMING SOON
        </span>
      );
    }
    return null;
  };

  const sup = agentData?.supervisor || null;

  const classifyLineTag = (rawLabel, secNum) => {
    const lower = (rawLabel || '').toLowerCase();
    if (lower.includes('factual data')) return { type: 'factual', label: 'Factual Data' };
    if (lower.includes('calculated metric')) return { type: 'calculated', label: 'Calculated Metric' };
    if (lower.includes('ai interpretation')) return { type: 'ai', label: 'AI Interpretation' };
    // Backward-compatible inference for older reports stored before Module 8
    if (secNum === 1 || secNum === 7) return { type: 'factual', label: 'Factual Data' };
    if (
      lower.includes('verdict') ||
      lower.includes('rating') ||
      lower.includes('summary') ||
      lower.includes('conflict') ||
      lower.includes('disclaimer') ||
      lower.includes('uncertainty') ||
      lower.includes('comparison') ||
      lower.includes('risk') ||
      lower.includes('condition')
    ) {
      return { type: 'ai', label: 'AI Interpretation' };
    }
    if (
      lower.includes('ratio') ||
      lower.includes('margin') ||
      lower.includes('volatility') ||
      lower.includes('drawdown') ||
      lower.includes('moving average') ||
      lower.includes('oscillator') ||
      lower.includes('growth') ||
      lower.includes('momentum') ||
      lower.includes('breakdown') ||
      lower.includes('scenario')
    ) {
      return { type: 'calculated', label: 'Calculated Metric' };
    }
    return { type: 'factual', label: 'Factual Data' };
  };

  const renderTypeDot = (tagInfo) => {
    if (!tagInfo) {
      return <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mt-1.5 shrink-0" title="Research Finding" />;
    }
    if (tagInfo.type === 'factual') {
      return (
        <span
          className="w-2 h-2 rounded-full bg-sky-400 mt-1.5 shrink-0 cursor-help ring-2 ring-sky-500/20"
          title="Factual Data (Official / API)"
          aria-label="Factual Data"
        />
      );
    }
    if (tagInfo.type === 'calculated') {
      return (
        <span
          className="w-2 h-2 rounded-full bg-amber-400 mt-1.5 shrink-0 cursor-help ring-2 ring-amber-500/20"
          title="Calculated Metric (Formulas)"
          aria-label="Calculated Metric"
        />
      );
    }
    return (
      <span
        className="w-2 h-2 rounded-full bg-purple-400 mt-1.5 shrink-0 cursor-help ring-2 ring-purple-500/20"
        title="AI Interpretation (Model / NLG)"
        aria-label="AI Interpretation"
      />
    );
  };

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const totalVisibleMatches = normalizedQuery
    ? rawSections.reduce((acc, sec) => {
        const lines = sec.trim().split('\n');
        const firstLine = lines[0] || '';
        if (!firstLine.startsWith('### ')) return acc;
        const numMatch = firstLine.match(/###\s+(\d+)\./);
        const secNum = numMatch ? parseInt(numMatch[1], 10) : 0;
        const hits = lines.slice(1).filter((line) => {
          const lt = line.trim();
          if (!lt || lt.startsWith('**⚠️') || lt.includes('Currency Notice')) return false;
          if (lt.startsWith('- **')) {
            const m = lt.match(/^-\s+\*\*(.*?)\*\*(.*)/);
            if (m) {
              const ti = classifyLineTag(m[1], secNum);
              if (typeFilter !== 'all' && ti.type !== typeFilter) return false;
              const cleanStr = `${m[1]} ${m[2]}`
                .replace(/\[FACTUAL DATA\]/gi, '')
                .replace(/\[CALCULATED METRIC(S)?\]/gi, '')
                .replace(/\[AI INTERPRETATION\]/gi, '')
                .toLowerCase();
              return cleanStr.includes(normalizedQuery);
            }
          }
          if (typeFilter !== 'all') return false;
          return lt.toLowerCase().includes(normalizedQuery);
        }).length;
        return acc + hits;
      }, 0)
    : 0;

  return (
    <div className="space-y-3.5">
      {/* Executive Scorecard Strip (At-a-Glance Summary) */}
      {agentData && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
          <div className="p-3 rounded-xl bg-[#070b11] border border-cyan-500/25">
            <div className="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">Fundamental Health</div>
            <div className="text-xs sm:text-sm font-bold text-cyan-300 mt-1 truncate">
              {agentData.fundamental?.verdict || 'N/A'}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#070b11] border border-purple-500/25">
            <div className="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">Technical Trend</div>
            <div className="text-xs sm:text-sm font-bold text-purple-300 mt-1 truncate">
              {agentData.technical?.trend_verdict || 'N/A'}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#070b11] border border-emerald-500/25">
            <div className="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">News Sentiment</div>
            <div className="text-xs sm:text-sm font-bold text-emerald-300 mt-1 truncate">
              {agentData.news?.overall_sentiment
                ? `${agentData.news.overall_sentiment} (${agentData.news.sentiment_score ?? 50}/100)`
                : 'N/A'}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#070b11] border border-red-500/25">
            <div className="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">Overall Risk Rating</div>
            <div className="text-xs sm:text-sm font-bold text-red-300 mt-1 truncate">
              {agentData.risk?.overall_risk_level || 'N/A'}
            </div>
          </div>
        </div>
      )}

      {/* UI-Only: Historical "What Changed?" Diff vs. Previous Report */}
      {agentData && previousReport?.agent_data && (() => {
        const prevAD = previousReport.agent_data;
        const currPrice =
          agentData.technical?.price_trend?.current_price ??
          agentData.risk?.alternative_scenarios?.current_price ??
          agentData.fundamental?.company_overview?.current_price ??
          null;
        const prevPrice =
          prevAD.technical?.price_trend?.current_price ??
          prevAD.risk?.alternative_scenarios?.current_price ??
          prevAD.fundamental?.company_overview?.current_price ??
          null;
        const priceDelta =
          currPrice != null && prevPrice != null && Number(prevPrice) > 0
            ? Number((((Number(currPrice) - Number(prevPrice)) / Number(prevPrice)) * 100).toFixed(2))
            : null;

        const currSent = agentData.news?.sentiment_score;
        const prevSent = prevAD.news?.sentiment_score;
        const sentDelta =
          currSent != null && prevSent != null ? Number((Number(currSent) - Number(prevSent)).toFixed(1)) : null;

        const currRisk = agentData.risk?.overall_risk_level || null;
        const prevRisk = prevAD.risk?.overall_risk_level || null;
        const prevDateStr = previousReport.created_at
          ? new Date(previousReport.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
          : 'Previous Run';

        if (priceDelta == null && sentDelta == null && (!currRisk || !prevRisk)) return null;

        return (
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-xl bg-[#0b1018] border border-cyan-500/25 text-[11px]">
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 text-[10px] font-bold uppercase tracking-wide">
                What Changed?
              </span>
              <span className="text-slate-400">vs. {prevDateStr} report</span>
            </div>
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
              {priceDelta != null && (
                <span className={`px-2 py-0.5 rounded-full border font-semibold ${
                  priceDelta > 0
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                    : priceDelta < 0
                    ? 'bg-red-500/15 text-red-300 border-red-500/30'
                    : 'bg-slate-700/40 text-slate-300 border-slate-600'
                }`}>
                  Price: {prevPrice} → {currPrice} ({priceDelta > 0 ? '+' : ''}{priceDelta}%)
                </span>
              )}
              {sentDelta != null && (
                <span className={`px-2 py-0.5 rounded-full border font-semibold ${
                  sentDelta > 0
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                    : sentDelta < 0
                    ? 'bg-red-500/15 text-red-300 border-red-500/30'
                    : 'bg-slate-700/40 text-slate-300 border-slate-600'
                }`}>
                  Sentiment: {prevSent} → {currSent} ({sentDelta > 0 ? '+' : ''}{sentDelta})
                </span>
              )}
              {currRisk && prevRisk && (
                <span className={`px-2 py-0.5 rounded-full border font-semibold ${
                  currRisk === prevRisk
                    ? 'bg-slate-700/40 text-slate-300 border-slate-600'
                    : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                }`}>
                  Risk: {currRisk === prevRisk ? `${currRisk} (Unchanged)` : `${prevRisk} → ${currRisk}`}
                </span>
              )}
            </div>
          </div>
        );
      })()}

      {/* UI-Only: Jump-to-Section Quick Pills */}
      <div className="flex items-center gap-1.5 flex-wrap">
        <span className="text-[10px] text-slate-400 font-semibold mr-1">Jump to:</span>
        {[
          { num: 1, label: '1. Overview' },
          { num: 2, label: '2. Fundamental' },
          { num: 3, label: '3. Technical' },
          { num: 4, label: '4. News' },
          { num: 5, label: '5. Risk' },
          { num: 6, label: '6. Conflicts' },
          { num: 7, label: '7. Sources' },
          { num: 8, label: '8. Limitations' },
        ].map((pill) => (
          <button
            key={pill.num}
            type="button"
            onClick={() => {
              setCollapsedSections((prev) => ({ ...prev, [pill.num]: false }));
              setTimeout(() => {
                const el = document.getElementById(`report-sec-${pill.num}`);
                el?.scrollIntoView({ behavior: 'smooth', block: 'start' });
              }, 40);
            }}
            className="px-2.5 py-1 rounded-full bg-[#0b1018] hover:bg-emerald-500/15 text-slate-300 hover:text-emerald-300 border border-[#1c2533] hover:border-emerald-500/40 text-[10px] font-semibold transition-colors"
          >
            {pill.label}
          </button>
        ))}
      </div>

      {/* Module 8: Clickable Fact vs. Calculation vs. AI Interpretation Filter + Collapse Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-xl bg-[#070b11] border border-[#1a2332] text-[11px]">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-slate-300">Transparency Filter:</span>
          {[
            { key: 'all', label: 'All', dot: 'bg-slate-300', active: 'bg-slate-700/60 text-white border-slate-500' },
            { key: 'factual', label: 'Factual Data', dot: 'bg-sky-400', active: 'bg-sky-500/25 text-sky-200 border-sky-400' },
            { key: 'calculated', label: 'Calculated', dot: 'bg-amber-400', active: 'bg-amber-500/25 text-amber-200 border-amber-400' },
            { key: 'ai', label: 'AI Interpretation', dot: 'bg-purple-400', active: 'bg-purple-500/25 text-purple-200 border-purple-400' },
          ].map((chip) => {
            const isSelected = typeFilter === chip.key;
            return (
              <button
                key={chip.key}
                type="button"
                onClick={() => setTypeFilter(isSelected && chip.key !== 'all' ? 'all' : chip.key)}
                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border font-semibold transition-colors ${
                  isSelected
                    ? chip.active
                    : 'bg-[#0b1018] text-slate-400 border-[#1c2533] hover:text-slate-200'
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${chip.dot}`} />
                {chip.label}
              </button>
            );
          })}
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <div className="relative">
            <Search className="w-3 h-3 text-slate-400 absolute left-2 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search report..."
              className="pl-6 pr-6 py-0.5 rounded-lg bg-[#0b1018] border border-[#1c2533] text-[11px] text-slate-200 placeholder-slate-500 focus:outline-none focus:border-emerald-500/50 w-40 sm:w-48"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white text-[10px] font-bold px-1"
                title="Clear search"
              >
                ×
              </button>
            )}
          </div>
          {searchQuery.trim() && (
            <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[10px] font-mono font-semibold">
              {totalVisibleMatches} {totalVisibleMatches === 1 ? 'match' : 'matches'}
            </span>
          )}
          <button
            type="button"
            onClick={handleCopySummary}
            className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-lg bg-[#0b1018] hover:bg-[#141c28] text-slate-300 border border-[#1c2533] text-[10px] font-semibold transition-colors"
            title="Copy Executive Scorecard summary"
          >
            {copiedSummary ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
            {copiedSummary ? 'Copied' : 'Copy Summary'}
          </button>
          <button
            type="button"
            onClick={() => toggleAllSections(anyExpanded)}
            className="px-2.5 py-0.5 rounded-lg bg-[#0b1018] hover:bg-[#141c28] text-slate-300 border border-[#1c2533] text-[10px] font-semibold transition-colors"
          >
            {anyExpanded ? 'Collapse All' : 'Expand All'}
          </button>
        </div>
      </div>

      {/* Bull Case vs. Bear Case Quick Takeaway */}
      {agentData && (() => {
        const bullPts = [];
        const bearPts = [];
        const fVerdict = agentData.fundamental?.verdict || '';
        const tVerdict = agentData.technical?.trend_verdict || '';
        const nSent = agentData.news?.overall_sentiment || '';
        const maxDD = agentData.risk?.drawdown_and_profit?.max_drawdown_pct;
        const maxProf = agentData.risk?.drawdown_and_profit?.max_profit_pct;
        const confSev = agentData.risk?.cross_agent_conflicts?.severity;

        if (fVerdict.toLowerCase().includes('healthy') || fVerdict.toLowerCase().includes('strong')) bullPts.push(`Fundamental: ${fVerdict}`);
        else if (fVerdict) bearPts.push(`Fundamental: ${fVerdict}`);
        if (tVerdict.toLowerCase().includes('upward') || tVerdict.toLowerCase().includes('bull')) bullPts.push(`Technical: ${tVerdict}`);
        else if (tVerdict.toLowerCase().includes('down') || tVerdict.toLowerCase().includes('bear')) bearPts.push(`Technical: ${tVerdict}`);
        if (nSent.toLowerCase().includes('positive')) bullPts.push(`News Sentiment: ${nSent} (${agentData.news?.sentiment_score ?? 50}/100)`);
        else if (nSent.toLowerCase().includes('negative')) bearPts.push(`News Sentiment: ${nSent} (${agentData.news?.sentiment_score ?? 50}/100)`);
        if (maxProf != null && maxProf > 0) bullPts.push(`1Y Max Profit Run-Up: +${maxProf}%`);
        if (maxDD != null && maxDD < -10) bearPts.push(`1Y Max Drawdown: ${maxDD}%`);
        if (confSev && confSev !== 'Low') bearPts.push(`Cross-Agent Conflict Severity: ${confSev}`);

        if (bullPts.length === 0 && bearPts.length === 0) return null;
        return (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="p-3.5 rounded-xl bg-emerald-500/5 border border-emerald-500/25 space-y-1.5">
              <div className="text-[11px] font-bold text-emerald-300 uppercase tracking-wide">Bull Case Signals</div>
              {bullPts.length > 0 ? (
                <ul className="space-y-1 text-xs text-slate-300">
                  {bullPts.map((pt, i) => <li key={i}>• {pt}</li>)}
                </ul>
              ) : (
                <p className="text-xs text-slate-400 italic">No dominant bullish signals detected.</p>
              )}
            </div>
            <div className="p-3.5 rounded-xl bg-red-500/5 border border-red-500/25 space-y-1.5">
              <div className="text-[11px] font-bold text-red-300 uppercase tracking-wide">Bear Case / Watchouts</div>
              {bearPts.length > 0 ? (
                <ul className="space-y-1 text-xs text-slate-300">
                  {bearPts.map((pt, i) => <li key={i}>• {pt}</li>)}
                </ul>
              ) : (
                <p className="text-xs text-slate-400 italic">No major bearish red flags detected.</p>
              )}
            </div>
          </div>
        );
      })()}

      {sup && (
        <div className="p-4 rounded-2xl bg-[#070b11] border border-cyan-500/30 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                LANGGRAPH SUPERVISOR
              </span>
              <span className="text-xs font-bold text-white">Multi-Agent Orchestration &amp; Excel Validation</span>
            </div>
            <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
              sup.final_status === 'Completed'
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
            }`}>
              {sup.final_status || 'Completed'} • {sup.validation_report?.passed_count ?? 4}/{sup.validation_report?.total_agents ?? 4} Validated{sup.total_duration_sec ? ` • ${sup.total_duration_sec}s` : ''}
            </span>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
            {[
              { key: 'fundamental', label: 'Fundamental Agent' },
              { key: 'technical', label: 'Technical Agent' },
              { key: 'news', label: 'News & Sentiment' },
              { key: 'risk', label: 'Risk & Conflicts' },
            ].map((item) => {
              const st = sup.agent_statuses?.[item.key] || 'Completed';
              const att = sup.attempts?.[item.key] || 1;
              const dur = sup.durations_sec?.[item.key];
              return (
                <div key={item.key} className="bg-[#0b1018] border border-[#1a2332] rounded-xl px-3 py-2 flex items-center justify-between">
                  <div>
                    <div className="text-[11px] font-semibold text-slate-200">{item.label}</div>
                    <div className="text-[10px] text-slate-400 font-mono">
                      Attempts: {att}{dur != null ? ` • ${dur}s` : ''}
                    </div>
                  </div>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                    st === 'Completed' ? 'bg-emerald-500/15 text-emerald-300' : 'bg-amber-500/15 text-amber-300'
                  }`}>
                    {st}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {(() => {
        const q = searchQuery.trim().toLowerCase();
        const isSearching = q.length > 0;
        const isFiltering = isSearching || typeFilter !== 'all';

        const highlightText = (text) => {
          if (!isSearching || !text) return text;
          const parts = String(text).split(new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'ig'));
          return parts.map((part, i) =>
            part.toLowerCase() === q ? (
              <mark key={i} className="bg-amber-400/30 text-amber-100 rounded px-0.5">
                {part}
              </mark>
            ) : (
              part
            )
          );
        };

        const renderedSections = rawSections.map((sec, idx) => {
          const trimmed = sec.trim();
          if (!trimmed) return null;

          const lines = trimmed.split('\n');
          const firstLine = lines[0] || '';
          const isHeader = firstLine.startsWith('### ');

          // Extract section number and clean title
          let secNumber = idx + 1;
          let cleanTitle = firstLine;
          let badges = [];

          if (isHeader) {
            const numMatch = firstLine.match(/###\s+(\d+)\./);
            if (numMatch) secNumber = parseInt(numMatch[1], 10);

            const tagMatches = firstLine.match(/\[(.*?)\]/g) || [];
            badges = tagMatches.map((t) => t.replace(/[\[\]]/g, ''));

            cleanTitle = firstLine
              .replace(/^###\s+\d+\.\s*/, '')
              .replace(/\[.*?\]/g, '')
              .trim();
          }

          if (!isHeader) {
            return null;
          }

          const IconComponent = SECTION_ICONS[secNumber] || Sparkles;
          const bodyLines = lines.slice(1);
          const isCollapsed = isSearching ? false : !!collapsedSections[secNumber];

          const visibleBodyItems = bodyLines
            .map((line, lIdx) => {
              const lineTrim = line.trim();
              if (!lineTrim) return null;

              if (lineTrim.startsWith('**⚠️') || lineTrim.includes('Currency Notice')) {
                return null;
              }

              if (lineTrim.startsWith('- **')) {
                const match = lineTrim.match(/^-\s+\*\*(.*?)\*\*(.*)/);
                if (match) {
                  const tagInfo = classifyLineTag(match[1], secNumber);
                  if (typeFilter !== 'all' && tagInfo.type !== typeFilter) {
                    return null;
                  }
                  const label = match[1]
                    .replace(/\[FACTUAL DATA\]/gi, '')
                    .replace(/\[CALCULATED METRIC(S)?\]/gi, '')
                    .replace(/\[AI INTERPRETATION\]/gi, '')
                    .replace(/\[.*?\]/g, '')
                    .trim();
                  const val = match[2]
                    .trim()
                    .replace(/^:/, '')
                    .replace(/\[FACTUAL DATA\]/gi, '')
                    .replace(/\[CALCULATED METRIC(S)?\]/gi, '')
                    .replace(/\[AI INTERPRETATION\]/gi, '')
                    .trim();

                  if (isSearching && !`${label} ${val}`.toLowerCase().includes(q)) {
                    return null;
                  }

                  const isComingSoon =
                    val.includes('Coming Soon') ||
                    val.includes('in development') ||
                    val.includes('Scheduled for Module') ||
                    val.includes('Autonomous Agent');

                  const urlMatch = val.match(/(https?:\/\/[^\s\)]+)/);

                  return (
                    <div key={lIdx} className="flex items-start gap-2.5 py-0.5">
                      {renderTypeDot(tagInfo)}
                      <div className="flex-1">
                        <span className="font-semibold text-slate-200">{highlightText(label)}:</span>{' '}
                        {isComingSoon ? (
                          <div className="mt-1 p-2 rounded-lg bg-purple-950/25 border border-purple-500/30 text-purple-300 text-[11px] flex items-center gap-2">
                            <span>{highlightText(val.replace(/\*/g, ''))}</span>
                          </div>
                        ) : urlMatch ? (
                          <span className="text-slate-300">
                            {highlightText(val.split(urlMatch[0])[0])}
                            <a
                              href={urlMatch[0]}
                              target="_blank"
                              rel="noreferrer"
                              className="text-cyan-400 underline hover:text-cyan-300 inline-flex items-center gap-0.5 ml-1"
                            >
                              {urlMatch[0]}
                              <ExternalLink className="w-2.5 h-2.5 inline" />
                            </a>
                            {highlightText(val.split(urlMatch[0])[1])}
                          </span>
                        ) : (
                          <span className="text-slate-300">{highlightText(val)}</span>
                        )}
                      </div>
                    </div>
                  );
                }
              }

              if (typeFilter !== 'all') return null;
              if (isSearching && !lineTrim.toLowerCase().includes(q)) return null;

              return (
                <p key={lIdx} className="text-slate-400">
                  {highlightText(lineTrim)}
                </p>
              );
            })
            .filter(Boolean);

          // Hide sections with zero matching lines when searching or filtering
          if (isFiltering && visibleBodyItems.length === 0) {
            return null;
          }

          return (
            <div
              key={idx}
              id={`report-sec-${secNumber}`}
              className="scroll-mt-4 p-4 rounded-2xl bg-[#0a0e15] border border-[#1a2332] shadow-sm hover:border-[#223044] transition-colors space-y-3"
            >
              {/* Section Header (Clickable to Collapse / Expand) */}
              <button
                type="button"
                onClick={() => toggleSection(secNumber)}
                className={`w-full flex items-center justify-between flex-wrap gap-2 text-left ${isCollapsed ? '' : 'pb-2.5 border-b border-[#141b25]'}`}
              >
                <div className="flex items-center gap-2.5">
                  <div className="w-7 h-7 rounded-lg bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-center text-emerald-400 shrink-0">
                    <IconComponent className="w-3.5 h-3.5" />
                  </div>
                  <div>
                    <h5 className="text-xs sm:text-sm font-bold text-white flex items-center gap-1.5">
                      <span className="text-slate-400 font-mono text-xs">{secNumber}.</span>
                      <span>{cleanTitle}</span>
                    </h5>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 flex-wrap">
                  {badges.map((b) => renderBadge(b))}
                  {isSearching && (
                    <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[9px] font-mono">
                      {visibleBodyItems.length}
                    </span>
                  )}
                  {isCollapsed ? (
                    <ChevronRight className="w-4 h-4 text-slate-400" />
                  ) : (
                    <ChevronDown className="w-4 h-4 text-slate-400" />
                  )}
                </div>
              </button>

              {/* Section Content */}
              {!isCollapsed && (
                <div className="space-y-2 text-xs text-slate-300 leading-relaxed font-sans">
                  {visibleBodyItems}
                  {!isSearching && renderSectionChart(secNumber)}
                </div>
              )}
            </div>
          );
        }).filter(Boolean);

        if (isFiltering && renderedSections.length === 0) {
          return (
            <div className="p-8 rounded-2xl bg-[#0a0e15] border border-[#1a2332] text-center space-y-2">
              <p className="text-sm text-slate-300 font-medium">
                No report lines match {isSearching ? `"${searchQuery.trim()}"` : 'the selected filter'}.
              </p>
              <button
                type="button"
                onClick={() => {
                  setSearchQuery('');
                  setTypeFilter('all');
                }}
                className="px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/30 text-xs font-semibold"
              >
                Reset Search &amp; Filters
              </button>
            </div>
          );
        }

        return renderedSections;
      })()}
    </div>
  );
};

export default StructuredReportViewer;
