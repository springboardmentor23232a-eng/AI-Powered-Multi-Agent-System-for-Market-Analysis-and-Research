import React from 'react';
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
  ExternalLink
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

export const StructuredReportViewer = ({ content, agentData = null }) => {
  if (!content) return null;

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
        <div data-report-chart="sec-2" className="mt-3 p-3.5 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-3">
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span className="font-semibold text-cyan-300">Revenue & Net Income Trajectory</span>
            <div className="flex gap-3">
              <span className="text-cyan-400">■ Revenue</span>
              <span className="text-emerald-400">■ Net Income</span>
            </div>
          </div>
          <div className="flex items-end justify-around gap-3 h-28 pt-2 border-b border-[#1c2533]">
            {bars.map((b, i) => {
              const revH = Math.max(8, Math.round(((Number(b.revenue) || 0) / maxVal) * 86));
              const niH = Math.max(6, Math.round((Math.max(0, Number(b.net_income) || 0) / maxVal) * 86));
              return (
                <div key={i} className="flex flex-col items-center gap-1">
                  <div className="flex items-end gap-1">
                    <div className="w-4 rounded-t bg-cyan-500" style={{ height: `${revH}px` }} title={`Revenue: ${b.revenue_formatted}`} />
                    <div className="w-4 rounded-t bg-emerald-500" style={{ height: `${niH}px` }} title={`Net Income: ${b.net_income_formatted}`} />
                  </div>
                  <span className="text-[10px] font-mono text-slate-400">{b.year}</span>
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
        <div data-report-chart="sec-3" className="mt-3 p-3 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-1.5">
          <div className="flex justify-between text-[11px] text-slate-400">
            <span className="font-semibold text-purple-300">Technical Trend & ML Horizon ({fc.horizon_label})</span>
            <span className="font-mono text-slate-300">Target: {fc.predicted_end_price} ({fc.predicted_change_pct >= 0 ? '+' : ''}{fc.predicted_change_pct}%)</span>
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto bg-[#06090e] rounded-lg">
            <line x1={midX} y1={padT} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="4 3" strokeWidth="1.2" />
            <text x={padL - 4} y={yFor(maxV) + 3} textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">{maxV.toFixed(0)}</text>
            <text x={padL - 4} y={yFor(minV) + 3} textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">{minV.toFixed(0)}</text>
            <polyline fill="none" stroke="#38bdf8" strokeWidth="1.8" points={pCoords} />
            <polyline fill="none" stroke={futCol} strokeWidth="1.8" strokeDasharray="4 3" points={fCoords} />
            <text x={padL} y={H - 5} fill="#64748b" fontSize="8" fontFamily="monospace">{past[0].date}</text>
            <text x={midX} y={H - 5} textAnchor="middle" fill="#facc15" fontSize="8" fontFamily="monospace">TODAY</text>
            <text x={W - padR} y={H - 5} textAnchor="end" fill="#c084fc" fontSize="8" fontFamily="monospace">{fut[fut.length - 1].date}</text>
          </svg>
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
        <div data-report-chart="sec-4" className="mt-3 p-3.5 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-2.5">
          <div className="flex justify-between text-[11px]">
            <span className="font-semibold text-emerald-300">Sentiment Distribution ({tot} Articles)</span>
            <span className="font-mono text-slate-300">Pos: {sb.positive} ({pPct}%) | Neu: {sb.neutral} ({nPct}%) | Neg: {sb.negative} ({negPct}%)</span>
          </div>
          <div className="w-full h-3 rounded-full bg-[#141c28] overflow-hidden flex">
            {pPct > 0 && <div className="bg-emerald-500 h-full" style={{ width: `${pPct}%` }} />}
            {nPct > 0 && <div className="bg-amber-400 h-full" style={{ width: `${nPct}%` }} />}
            {negPct > 0 && <div className="bg-red-500 h-full" style={{ width: `${negPct}%` }} />}
          </div>
          {events.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
              {events.map(([evName, evCount]) => (
                <div key={evName} className="bg-[#0b1018] border border-[#1a2332] rounded-lg px-2.5 py-1.5 flex items-center justify-between text-[10px]">
                  <span className="text-slate-300 truncate">{evName}</span>
                  <span className="font-mono font-bold text-emerald-300 ml-1">{evCount}</span>
                </div>
              ))}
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
          <div className="pt-2 border-t border-[#1a2332] space-y-1">
            <div className="flex justify-between text-[11px] text-slate-400">
              <span className="font-semibold text-purple-300">Alternative Scenarios ({scen.horizon_label})</span>
              <span className="font-mono text-slate-300">
                High {scen.summary?.high?.change_pct >= 0 ? '+' : ''}{scen.summary?.high?.change_pct}% | Mixed {scen.summary?.mixed?.change_pct >= 0 ? '+' : ''}{scen.summary?.mixed?.change_pct}% | Low {scen.summary?.low?.change_pct}%
              </span>
            </div>
            <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto bg-[#06090e] rounded-lg">
              <line x1={midX} y1={padT} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="4 3" strokeWidth="1.2" />
              <text x={padL - 4} y={syFor(sMax) + 3} textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">{sMax.toFixed(0)}</text>
              <text x={padL - 4} y={syFor(sMin) + 3} textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">{sMin.toFixed(0)}</text>
              <polyline fill="none" stroke="#38bdf8" strokeWidth="1.8" points={sPast} />
              <polyline fill="none" stroke="#10b981" strokeWidth="1.6" strokeDasharray="4 3" points={toSFut(highS)} />
              <polyline fill="none" stroke="#f59e0b" strokeWidth="1.6" strokeDasharray="4 3" points={toSFut(mixS)} />
              <polyline fill="none" stroke="#ef4444" strokeWidth="1.6" strokeDasharray="4 3" points={toSFut(lowS)} />
              <text x={padL} y={H - 5} fill="#64748b" fontSize="8" fontFamily="monospace">{past[0].date}</text>
              <text x={midX} y={H - 5} textAnchor="middle" fill="#facc15" fontSize="8" fontFamily="monospace">TODAY</text>
              <text x={W - padR} y={H - 5} textAnchor="end" fill="#c084fc" fontSize="8" fontFamily="monospace">{highS[highS.length - 1].date}</text>
            </svg>
          </div>
        );
      }

      return (
        <div data-report-chart="sec-5" className="mt-3 p-3 rounded-xl bg-[#070b11] border border-[#1a2332] space-y-2.5">
          <div className="flex justify-between text-[11px] text-slate-400">
            <span className="font-semibold text-red-300">1Y Cumulative Profit vs. Maximum Drawdown</span>
            <span className="font-mono text-slate-300">Max DD: {agentData.risk.drawdown_and_profit?.max_drawdown_pct}% | Max Profit: +{agentData.risk.drawdown_and_profit?.max_profit_pct}%</span>
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto bg-[#06090e] rounded-lg">
            <line x1={padL} y1={yFor(0)} x2={W - padR} y2={yFor(0)} stroke="#475569" strokeWidth="1" />
            <text x={padL - 4} y={yFor(maxV) + 3} textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">+{maxV.toFixed(0)}%</text>
            <text x={padL - 4} y={yFor(minV) + 3} textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">{minV.toFixed(0)}%</text>
            <polyline fill="none" stroke="#ef4444" strokeWidth="1.6" points={ddPts} />
            <polyline fill="none" stroke="#10b981" strokeWidth="1.8" points={cumPts} />
            <text x={padL} y={H - 5} fill="#64748b" fontSize="8" fontFamily="monospace">{ddS[0].date}</text>
            <text x={W - padR} y={H - 5} textAnchor="end" fill="#64748b" fontSize="8" fontFamily="monospace">{ddS[ddS.length - 1].date}</text>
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

  return (
    <div className="space-y-3.5">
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

      {rawSections.map((sec, idx) => {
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
          // Ignore preambles (such as legacy currency notices) before Section 1 to prevent duplicate popups
          return null;
        }

        const IconComponent = SECTION_ICONS[secNumber] || Sparkles;
        const bodyLines = lines.slice(1);

        return (
          <div
            key={idx}
            className="p-4 rounded-2xl bg-[#0a0e15] border border-[#1a2332] shadow-sm hover:border-[#223044] transition-all space-y-3"
          >
            {/* Section Header */}
            <div className="flex items-center justify-between flex-wrap gap-2 pb-2.5 border-b border-[#141b25]">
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
              </div>
            </div>

            {/* Section Content */}
            <div className="space-y-2 text-xs text-slate-300 leading-relaxed font-sans">
              {bodyLines.map((line, lIdx) => {
                const lineTrim = line.trim();
                if (!lineTrim) return null;

                // Suppress duplicate currency notice (it is already cleanly displayed in Executive Synthesis)
                if (lineTrim.startsWith('**⚠️') || lineTrim.includes('Currency Notice')) {
                  return null;
                }

                // Bullet point parsing
                if (lineTrim.startsWith('- **')) {
                  const match = lineTrim.match(/^-\s+\*\*(.*?)\*\*(.*)/);
                  if (match) {
                    const label = match[1]
                      .replace(/\[FACTUAL DATA\]/gi, '')
                      .replace(/\[CALCULATED METRIC(S)?\]/gi, '')
                      .replace(/\[.*?\]/g, '')
                      .trim();
                    let val = match[2]
                      .trim()
                      .replace(/^:/, '')
                      .replace(/\[FACTUAL DATA\]/gi, '')
                      .replace(/\[CALCULATED METRIC(S)?\]/gi, '')
                      .trim();

                    // Check if value is an upcoming agent notice
                    const isComingSoon =
                      val.includes('Coming Soon') ||
                      val.includes('in development') ||
                      val.includes('Scheduled for Module') ||
                      val.includes('Autonomous Agent');

                    // Check for URL
                    const urlMatch = val.match(/(https?:\/\/[^\s\)]+)/);

                    return (
                      <div key={lIdx} className="flex items-start gap-2 py-0.5">
                        <span className="text-emerald-400/80 mt-1 font-mono text-[10px]">▸</span>
                        <div className="flex-1">
                          <span className="font-semibold text-slate-200">{label}:</span>{' '}
                          {isComingSoon ? (
                            <div className="mt-1 p-2 rounded-lg bg-purple-950/25 border border-purple-500/30 text-purple-300 text-[11px] flex items-center gap-2">
                              <span>{val.replace(/\*/g, '')}</span>
                            </div>
                          ) : urlMatch ? (
                            <span className="text-slate-300">
                              {val.split(urlMatch[0])[0]}
                              <a
                                href={urlMatch[0]}
                                target="_blank"
                                rel="noreferrer"
                                className="text-cyan-400 underline hover:text-cyan-300 inline-flex items-center gap-0.5 ml-1"
                              >
                                {urlMatch[0]}
                                <ExternalLink className="w-2.5 h-2.5 inline" />
                              </a>
                              {val.split(urlMatch[0])[1]}
                            </span>
                          ) : (
                            <span className="text-slate-300">{val}</span>
                          )}
                        </div>
                      </div>
                    );
                  }
                }

                return (
                  <p key={lIdx} className="text-slate-400">
                    {lineTrim}
                  </p>
                );
              })}
              {renderSectionChart(secNumber)}
            </div>
          </div>
        );
      })}
    </div>
  );
};

export default StructuredReportViewer;
