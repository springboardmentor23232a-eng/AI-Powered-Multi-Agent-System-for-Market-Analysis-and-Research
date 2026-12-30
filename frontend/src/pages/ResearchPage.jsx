import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Research, Watchlist } from '../api'
import PriceChart from '../components/PriceChart'
import { ArrowLeft, BarChart3, BookmarkCheck, BookmarkPlus, ClipboardList, FileCode2, FileText, ListOrdered, Network, Sheet, Trash2 } from 'lucide-react'
import AgentMap from '../components/AgentMap'
import EvaluationChip from '../components/EvaluationChip'
import ReportView, { ReportSummary, sectionAnchor } from '../components/ReportView'
import useTaskSteps from '../hooks/useTaskSteps'
import useExecution from '../hooks/useExecution'
import Tabs, { TabPanel } from '../components/Tabs'
import { Badge, ReportBadge, RiskBadge, RouteChip, StabilityBadge, TrendBadge } from '../components/Badges'
import { Glossary, ModeHeight, ViewToggle, useDetailed } from '../components/Experience'
import { CompareQuick, KeyTiles, SummaryCard } from '../components/SimpleView'
import { comparisonSimple, fundamentalSimple, newsSimple, overviewSimple, riskSimple, technicalSimple } from '../simple'
import { ReturnsHistogram, TechnicalFigure } from '../components/charts/TechnicalCharts'
import { DuPontChart, PeerBubble, RatioTrends, RevenueIncomeChart } from '../components/charts/FundamentalCharts'
import { EventTimeline, PublisherSentiment, SentimentTimeline } from '../components/charts/NewsCharts'
import { CorrelationHeatmap, RiskRadar, ScenarioFanChart, VarHistogram } from '../components/charts/RiskCharts'
import { DataQualityCard, RiskReturnScatter, SupervisorGantt, seriesWindow } from '../components/charts/MoreCharts'
import CompareChart from '../components/CompareChart'
import ChartBlock from '../components/ChartBlock'
import PdfMenu from '../components/PdfMenu'
import ComparisonPanel from '../components/ComparisonPanel'
import NewsPanel from '../components/NewsPanel'
import RiskPanel from '../components/RiskPanel'
import SupervisorTimeline from '../components/SupervisorTimeline'
import SimilarCompanies from '../components/SimilarCompanies'
import { ConditionsTable, IndicatorTiles, SignalBadge, TrendDetails } from '../components/TechnicalPanels'
import { Alert, Button, Card, Spinner, StatusBadge } from '../components/ui'
import { VOL_1Y, big, dateTime, ddWindow, disagreementText, label, mult, num, pct, valuationNote } from '../format'

const assessmentTone = { strong: 'up', moderate: 'accent', mixed: 'warn', weak: 'down', insufficient_data: 'muted' }

const PEER_METRIC_NAMES = {
  pe_ratio: 'P/E',
  pb_ratio: 'P/B',
  roe: 'ROE',
  net_margin: 'Net margin',
  debt_to_equity: 'Debt-to-equity',
  revenue_growth: 'Revenue growth',
}

const METRIC_ROWS = [
  ['Revenue', 'revenue', big],
  ['Net income', 'net_income', big],
  ['Revenue growth', 'revenue_growth', pct],
  ['Net income growth', 'net_income_growth', pct],
  ['Gross margin', 'gross_margin', pct],
  ['Operating margin', 'operating_margin', pct],
  ['Net margin', 'net_margin', pct],
  ['ROE', 'roe', pct],
  ['ROA', 'roa', pct],
  ['Debt-to-equity', 'debt_to_equity', mult],
  ['Current ratio', 'current_ratio', mult],
  ['Interest coverage', 'interest_coverage', mult],
  ['EPS', 'eps', num],
  ['Free cash flow', 'free_cash_flow', big],
]

const SUP_VIEW_KEY = 'stockit.supervisorView'
function storedSupervisorView() {
  try {
    const v = localStorage.getItem(SUP_VIEW_KEY)
    return v === 'map' || v === 'timeline' ? v : null
  } catch {
    return null
  }
}

export default function ResearchPage() {
  const { id } = useParams()
  return <ResearchView id={id} />
}

function ResearchView({ id }) {
  const navigate = useNavigate()
  const [task, setTask] = useState(null)
  const [error, setError] = useState('')
  const [detailed, setDetailed] = useDetailed()
  const [params, setParams] = useSearchParams()
  const [saved, setSaved] = useState(null) // this stock's watchlist entry, if any

  const load = useCallback(() => Research.get(id).then(setTask).catch((e) => setError(e.message)), [id])
  const isRunning = ['Pending', 'Processing'].includes(task?.status)
  // the routing and each step's live status: one polling loop shared by the agent map, the timeline and the chips below
  const { data: plan, reload: reloadSteps } = useTaskSteps(id, isRunning)
  const { mode: runMode, run: execRun, runAgain } = useExecution(id)
  const execState = execRun?.state
  useEffect(() => {
    // this tab's execute request ended: show the final state now instead of at the next poll
    if (execState === 'done' || execState === 'failed' || execState === 'busy') {
      load()
      reloadSteps()
    }
  }, [execState, load, reloadSteps])
  const [supChoice, setSupChoice] = useState(storedSupervisorView) // 'map' | 'timeline' | null (not chosen yet)
  const [supDefault, setSupDefault] = useState(null) // fixed when the task first loads, so the map does not vanish when the task finishes
  const [openStep, setOpenStep] = useState(null) // the step opened in the timeline
  const [mapStep, setMapStep] = useState(null) // the node selected on the agent map
  const [highlight, setHighlight] = useState(null) // { agent, at }: a report "by ..." badge points at this agent's node

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!task || !['Pending', 'Processing'].includes(task.status)) return
    const t = setInterval(load, 2500)
    return () => clearInterval(t)
  }, [task, load])

  const loadedStatus = task?.status
  useEffect(() => {
    if (loadedStatus && !supDefault) setSupDefault(['Pending', 'Processing'].includes(loadedStatus) || window.location.hash === '#agent-map' ? 'map' : 'timeline')
  }, [loadedStatus, supDefault])

  useEffect(() => {
    if (!highlight) return undefined
    const t = setTimeout(() => setHighlight(null), 4000)
    return () => clearTimeout(t)
  }, [highlight])

  // links with a #section anchor open a section of the report (#risk-drawdown, #supervisor-timeline, ...)
  const planLoaded = !!plan
  useEffect(() => {
    if (!task || !window.location.hash) return
    const el = document.getElementById(window.location.hash.slice(1))
    if (el) setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 150)
  }, [task?.task_id, task?.status, planLoaded])

  const taskTicker = task?.ticker
  const taskMarket = task?.market
  useEffect(() => {
    if (!taskTicker) return
    Watchlist.list().then((l) => setSaved(l.find((w) => w.ticker === taskTicker && w.market === taskMarket) || false)).catch(() => setSaved(false))
  }, [taskTicker, taskMarket])

  const toggleWatch = async () => {
    try {
      if (saved) {
        await Watchlist.remove(saved.saved_stock_id)
        setSaved(false)
      } else {
        setSaved(await Watchlist.add({ ticker: task.ticker, market: task.market, company_name: task.company_name }))
      }
    } catch (e) {
      setError(e.message)
    }
  }

  const remove = async () => {
    if (!window.confirm('Delete this research task and its report?')) return
    try {
      await Research.remove(id)
      navigate('/')
    } catch (e) {
      setError(e.message)
    }
  }

  if (error && !task) return <Alert>{error}</Alert>
  if (!task) return <Spinner className="mt-16" />

  const results = Object.fromEntries(task.agent_results.map((a) => [a.agent_name, a]))
  const marketData = results.market_data?.output_json
  const fundamentalResult = results.fundamental_analysis
  const f = fundamentalResult?.output_json
  const technicalResult = results.technical_analysis
  const t = technicalResult?.output_json
  const newsResult = results.news_analysis
  const news = newsResult?.output_json
  const riskResult = results.risk_analysis
  const risk = riskResult?.output_json
  const running = ['Pending', 'Processing'].includes(task.status)
  const report = results.report_agent?.output_json // the Report Generation Agent's sections, labels and numbered sources
  const view = report ? (params.get('view') === 'details' ? 'details' : 'report') : 'details'
  const setView = (v) => setParams((p) => { const n = new URLSearchParams(p); if (v === 'report') n.delete('view'); else n.set('view', v); return n }, { replace: true })
  const comparisonResult = results.comparison_agent
  const cmp = comparisonResult?.output_json
  const comparing = plan?.mode === 'comparison' || !!cmp
  const roleOf = Object.fromEntries((plan?.steps || []).map((s) => [s.step, s.role]))
  const supporting = (step) => roleOf[step] === 'supporting'
  const notRequested = comparing ? [] : ['technical', 'fundamental', 'news', 'risk'].filter((k) => roleOf[k] === 'not_needed')
  const title = comparing && plan?.companies?.length > 1 ? plan.companies.map((c) => c.ticker).join(' vs ') : task.ticker

  const name = task.company_name || task.ticker
  const peerTickers = (f?.peer_comparison?.peers || []).filter((p) => p.market === task.market).map((p) => p.ticker)
  const technicalCharts = t ? (
    <>
      <TechnicalFigure series={t.analysis.series} conditions={t.analysis.conditions} currency={t.analysis.currency} ticker={task.ticker} />
      {detailed && <ReturnsHistogram series={t.analysis.series} ticker={task.ticker} />}
    </>
  ) : null
  const fundamentalCharts = f ? (
    <>
      <RevenueIncomeChart years={f.metrics.years} currency={f.metrics.currency} ticker={task.ticker} />
      <PeerBubble metrics={f.metrics} peers={f.peer_comparison} ticker={task.ticker} />
      {detailed && <RatioTrends years={f.metrics.years} ticker={task.ticker} />}
      {detailed && <DuPontChart years={f.metrics.years} ticker={task.ticker} />}
    </>
  ) : null
  const newsCharts = news ? (
    <>
      <SentimentTimeline items={news.items} bars={marketData?.bars} currency={marketData?.currency} ticker={task.ticker} />
      {detailed && <EventTimeline news={news} ticker={task.ticker} />}
      {detailed && <PublisherSentiment items={news.items} ticker={task.ticker} />}
    </>
  ) : null
  const riskCharts = risk ? (
    <>
      <RiskRadar risk={risk} ticker={task.ticker} />
      <ScenarioFanChart scenarios={risk.scenarios} series={marketData?.bars} ticker={task.ticker} />
      {detailed && <VarHistogram vol={risk.volatility} currency={risk.currency} ticker={task.ticker} />}
      {detailed && <CorrelationHeatmap tickers={[task.ticker, ...peerTickers]} market={task.market} />}
    </>
  ) : null
  const cmpTickers = cmp ? cmp.companies.map((c) => c.ticker) : []
  // The charts use each company's price-analysis window; the table's "Price change" uses the market-data window, which can start a
  // trading day earlier. Say so whenever the two numbers differ, instead of showing two returns without explanation.
  const cmpWin = seriesWindow(cmp?.stocks)
  const tableReturn = cmp?.rows?.find((r) => r.key === 'period_return')?.values || {}
  const windowDiffers = (cmp?.stocks || []).some((x) => x.period_return != null && tableReturn[x.ticker] != null && Math.abs(x.period_return - tableReturn[x.ticker]) > 0.0005)
  const windowNote = windowDiffers ? `The table's "Price change" uses the market-data window, which starts a trading day earlier, so it differs slightly (${(cmp.stocks || []).filter((x) => tableReturn[x.ticker] != null).map((x) => `${x.ticker} ${(tableReturn[x.ticker] * 100).toFixed(1)}%`).join(', ')}).` : ''
  const chartedStocks = (cmp?.stocks || []).filter((x) => x.series?.length)
  const comparisonCharts = cmp ? (
    <>
      <ChartBlock title="Performance rebased to 100" label="calculated"
        means={cmpWin ? `From ${cmpWin.first} to ${cmpWin.last}: ${chartedStocks.map((x) => `${x.ticker} ended at ${x.series.at(-1).rebased.toFixed(1)} (${x.series.at(-1).rebased >= 100 ? '+' : ''}${(x.series.at(-1).rebased - 100).toFixed(1)}%)`).join(', ')}. A line above 100 means the price ended higher than where the chart starts.${windowNote ? ` ${windowNote}` : ''}` : null}
        values={chartedStocks.map((x) => [x.ticker, `${x.series.at(-1).rebased.toFixed(1)} on ${x.series.at(-1).date}`])}
        method={`Each close divided by the company's first close in the chart${cmpWin ? ` (${cmpWin.first})` : ''} x 100.${windowNote ? ` ${windowNote}` : ''}`}
        unavailable={(cmp.stocks || []).filter((x) => x.status === 'ok' && x.series?.length).length < 1 ? 'No price series were stored for the compared companies.' : null}>
        <CompareChart stocks={cmp.stocks} height={detailed ? 420 : 320} />
      </ChartBlock>
      <RiskReturnScatter stocks={cmp.stocks} period={cmp.period} note={windowNote} />
      {detailed && <CorrelationHeatmap tickers={cmpTickers.map((tk) => { const c = cmp.companies.find((x) => x.ticker === tk); return c?.market && c.market !== task.market ? `${tk}:${c.market}` : tk })} market={task.market} period={cmp.period} title="Correlation of daily returns" />}
    </>
  ) : null
  const simpleBySection = {
    overview: comparing ? null : overviewSimple(marketData, name),
    technical: technicalSimple(t?.analysis, name),
    fundamental: f ? fundamentalSimple(f.metrics, f.interpretation) : null,
    news: newsSimple(news),
    risk: riskSimple(risk, plan?.supervisor_conflicts?.length || 0),
  }
  const reportExtras = {
    overview: !comparing && marketData ? <DataQualityCard prices={marketData} /> : null,
    technical: technicalCharts,
    fundamental: fundamentalCharts,
    news: newsCharts,
    risk: riskCharts,
    comparison: cmp ? <>{!detailed && <CompareQuick data={comparisonSimple(cmp)} tickers={cmpTickers} />}{comparisonCharts}</> : null,
    process: plan && detailed ? <SupervisorGantt steps={plan.steps} taskId={task.task_id} /> : null,
  }

  const technicalBlock = (
    <>
      <div id="technical" className="scroll-mt-32">{t && <TechnicalSection t={t} detailed={detailed} name={task.company_name || task.ticker} />}</div>
      {technicalResult?.status === 'failed' && <Alert>Technical analysis failed: {technicalResult.error_message}</Alert>}
    </>
  )
  const fundamentalBlock = (
    <>
      <div id="fundamental" className="scroll-mt-32">{f && (detailed ? <FundamentalSummary f={f} /> : (
        <Card title="Fundamental analysis"><SummaryCard data={fundamentalSimple(f.metrics, f.interpretation)} /><KeyTiles tiles={fundamentalSimple(f.metrics)?.tiles} className="mt-3" /></Card>
      ))}</div>
      {f && <Card title="Fundamental charts"><div className="space-y-6">{fundamentalCharts}</div></Card>}
      {f && detailed && <FundamentalDetails f={f} />}
      {f && !detailed && <FundamentalSimple f={f} />}
      {fundamentalResult?.status === 'failed' && <Alert>Fundamental analysis failed: {fundamentalResult.error_message}</Alert>}
    </>
  )
  const newsBlock = (
    <>
      {news && !detailed && <Card title="News in plain words"><SummaryCard data={newsSimple(news)} /><KeyTiles tiles={newsSimple(news)?.tiles} className="mt-3" /></Card>}
      {news && <Card title="News charts"><div className="space-y-6">{newsCharts}</div></Card>}
      {news && <NewsPanel news={news} detailed={detailed} limit={detailed ? null : 5} />}
      {newsResult?.status === 'failed' && (
        <Card title="News & sentiment">
          <p className="text-sm text-beige-300">News analysis unavailable: {newsResult.error_message}. No news was used in this report.</p>
        </Card>
      )}
    </>
  )
  const riskBlock = (
    <>
      {risk && !detailed && <Card title="Risk in plain words"><SummaryCard data={riskSimple(risk, plan?.supervisor_conflicts?.length || 0)} /><KeyTiles tiles={riskSimple(risk)?.tiles} className="mt-3" /></Card>}
      {risk && <Card title="Risk charts"><div className="grid items-start gap-6 lg:grid-cols-2">{riskCharts}</div></Card>}
      {risk && <RiskPanel risk={risk} detailed={detailed} supervisorChecks={plan?.supervisor_conflicts?.length || 0} />}
      {riskResult?.status === 'failed' && (
        <Card title="Risk analysis">
          <p className="text-sm text-beige-300">Risk analysis unavailable: {riskResult.error_message}. The disagreement check between agents was not run for this report.</p>
        </Card>
      )}
    </>
  )
  const supportingShown = [['technical', technicalResult], ['fundamental', fundamentalResult], ['news', newsResult]].some(([k, r]) => supporting(k) && r)

  // "Agent map | Timeline": the map is the default for a task that is running when the page opens (or when a link asks for
  // #agent-map) and stays on when it finishes; a choice made with the toggle is remembered
  const supView = supChoice || supDefault || (running ? 'map' : 'timeline')
  const chooseSupView = (v) => {
    setSupChoice(v)
    try {
      localStorage.setItem(SUP_VIEW_KEY, v)
    } catch {
      /* storage unavailable (private mode): the choice lasts for this page only */
    }
  }
  const scrollToId = (elId) => setTimeout(() => document.getElementById(elId)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80)
  const showInTimeline = (step) => {
    setSupChoice('timeline')
    setOpenStep(step)
    scrollToId(`timeline-step-${step}`)
  }
  const jumpToSection = (section) => {
    if (view !== 'report') setView('report')
    scrollToId(sectionAnchor(section))
  }
  const showAuthor = (agent) => {
    setSupChoice('map')
    setHighlight({ agent, at: Date.now() })
  }
  const reportSections = report ? ['summary', ...report.sections.map((s) => s.id), 'sources'] : []

  const reportStatus = plan?.report_status
  const reportToc = report ? [
    [sectionAnchor('summary'), 'Summary', true],
    ['supervisor-timeline', 'Supervisor', true],
    ...report.sections.map((s) => [sectionAnchor(s.id), s.title.replace(' and uncertainty', '').replace(' analysis', ''), true]),
    [sectionAnchor('sources'), 'Sources', true],
  ] : null
  const toc = view === 'report' && reportToc ? reportToc : [
    ['summary', 'Summary', true],
    ['supervisor-timeline', 'Supervisor', true],
    ['comparison', 'Comparison', !!cmp],
    ['technical', 'Technical', !comparing && !supporting('technical') && !!t],
    ['prices', 'Price history', !comparing && !(t && !supporting('technical')) && !!marketData],
    ['fundamental', 'Fundamental', !comparing && !supporting('fundamental') && !!f],
    ['news', 'News', !comparing && !supporting('news') && !!news],
    ['risk', 'Risk', !comparing && !!risk],
    ['supporting', 'Supporting', supportingShown],
    ['data-quality', 'Data quality', !!marketData && !comparing],
    ['limitations', 'Limitations', !report && !!task.report?.limitations?.trim()],
    ['sources', 'Sources', !report && task.source_documents.length > 0],
  ].filter(([, , show]) => show)

  return (
    <div className="enter grid gap-6 lg:grid-cols-[180px_minmax(0,1fr)]">
      <TableOfContents items={toc} />
      <div className="min-w-0 space-y-6">
      <div>
        <Link to="/research" className="inline-flex items-center gap-1 text-sm text-orange-400 hover:underline"><ArrowLeft size={14} /> Research</Link>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-beige-50 sm:text-3xl">
          {title} {!comparing && task.company_name && <span className="font-normal text-beige-400">· {task.company_name}</span>}
        </h1>
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-beige-400">
          <StatusBadge status={task.status === 'Completed' && plan?.report_status === 'Partial' ? 'Partial' : task.status} /> <span className="tnum">{task.market} · {task.requested_period} · started {dateTime(task.created_at)}</span>
          {plan?.mode && <RouteChip mode={plan.mode} scope={plan.scope} />}
          {reportStatus && <ReportBadge status={reportStatus} />}
          <EvaluationChip taskId={task.task_id} ready={task.status === 'Completed'} />
        </p>
      </div>

      {/* Sticky action bar */}
      <div className="sticky top-16 z-10 -mx-1 flex flex-wrap items-center gap-2 rounded-2xl border border-white/[0.06] bg-ink-950/75 px-3 py-2 backdrop-blur-xl">
        <ViewToggle detailed={detailed} onChange={setDetailed} />
        <span className="hidden text-xs text-beige-500 sm:inline">{plan?.scope || ''}</span>
        <div className="ml-auto flex flex-wrap gap-2">
          {task.report && (
            <>
              <PdfMenu taskId={task.task_id} onError={setError} />
              <Button variant="secondary" className="px-3 py-1.5" title="Downloads always contain the full detailed report" onClick={() => Research.download(task.task_id, 'md').catch((e) => setError(e.message))}><FileCode2 size={14} /> Markdown</Button>
              <Button variant="secondary" className="px-3 py-1.5" title="Downloads always contain the full detailed report" onClick={() => Research.download(task.task_id, 'xlsx').catch((e) => setError(e.message))}><Sheet size={14} /> Excel</Button>
            </>
          )}
          {!comparing && saved !== null && (
            <Button variant="secondary" className="px-3 py-1.5" onClick={toggleWatch} title={saved ? 'Remove from watchlist' : 'Add to watchlist'}>
              {saved ? <><BookmarkCheck size={14} /> In watchlist</> : <><BookmarkPlus size={14} /> Watchlist</>}
            </Button>
          )}
          {!running && <Button variant="danger" className="px-3 py-1.5" onClick={remove}><Trash2 size={14} /> Delete</Button>}
        </div>
      </div>

      <Alert>{error}</Alert>
      {runMode === 'request' && running && execState !== 'running' && (task.status === 'Pending' || task.stalled || execState === 'failed') && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-200" role="status">
          <span>
            This research didn't finish{execState === 'failed' && execRun.error ? ` (${execRun.error})` : ''}. Nothing was invented for the missing parts.
          </span>
          <Button className="px-3 py-1.5" onClick={runAgain}>Run again</Button>
        </div>
      )}
      {runMode === 'request' && running && execState === 'busy' && !task.stalled && (
        <Alert kind="info">{execRun.error}. This page updates when it finishes.</Alert>
      )}
      <div id="supervisor-timeline" className="scroll-mt-32">
        <Card
          title="Supervisor: research process"
          actions={
            <div className="inline-flex rounded-lg border border-white/10 bg-white/[0.02] p-0.5 text-xs" role="group" aria-label="Show the research process as">
              {[['map', 'Agent map', Network], ['timeline', 'Timeline', ListOrdered]].map(([v, text, Icon]) => (
                <button key={v} type="button" aria-pressed={supView === v} onClick={() => chooseSupView(v)}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition ${supView === v ? 'bg-orange-500 text-ink-950' : 'text-beige-300 hover:text-beige-50'}`}>
                  <Icon size={13} aria-hidden /> {text}
                </button>
              ))}
            </div>
          }
        >
          {!plan ? (
            <Spinner />
          ) : supView === 'map' ? (
            <div id="agent-map" className="scroll-mt-36">
              {plan.request?.text && <p className="mb-2 text-sm text-beige-200"><span className="text-beige-500">Request:</span> “{plan.request.text}”</p>}
              {plan.scope && <p className="mb-3 flex flex-wrap items-center gap-2 text-xs text-beige-400"><RouteChip mode={plan.mode} scope={plan.scope} />{plan.plan_note}</p>}
              <AgentMap data={plan} selected={mapStep} onSelect={setMapStep} highlight={highlight} onShowTimeline={showInTimeline} onJump={jumpToSection} reportSections={reportSections} />
            </div>
          ) : (
            <SupervisorTimeline embedded taskId={task.task_id} data={plan} reload={reloadSteps} running={running} detailed={detailed} onChange={load} open={openStep} onOpen={setOpenStep} />
          )}
          {plan && detailed && <div className="mt-6 border-t border-white/[0.06] pt-5"><SupervisorGantt steps={plan.steps} taskId={task.task_id} /></div>}
        </Card>
      </div>
      {task.error_message && <Alert kind={task.status === 'Failed' ? 'error' : 'warning'}>{task.error_message}</Alert>}

      {report ? <ReportSummary report={report} onAuthor={showAuthor} /> : <ExecutiveSummary id="summary" plan={plan} reportStatus={reportStatus} running={running} marketData={marketData} t={t} f={f} news={news} risk={risk} cmp={cmp} roleOf={roleOf} comparing={comparing} />}

      {report && (
        <Tabs idBase="report-view" value={view} onChange={setView} tabs={[
          { id: 'report', label: 'Report', icon: FileText },
          { id: 'details', label: 'Charts and details', icon: BarChart3 },
        ]} />
      )}
      {report && <TabPanel idBase="report-view" id="report" value={view}><ReportView report={report} onAuthor={showAuthor} simple={simpleBySection} extras={reportExtras} /></TabPanel>}
      {view === 'details' && <>

      {cmp && (
        <div id="comparison" className="scroll-mt-32 space-y-6">
          {!detailed && <Card title="Comparison in plain words"><CompareQuick data={comparisonSimple(cmp)} tickers={cmp.companies.map((c) => c.ticker)} /></Card>}
          <Card title="Comparison charts"><div className="space-y-6">{comparisonCharts}</div></Card>
          {detailed && <ComparisonPanel cmp={cmp} detailed={detailed} />}
        </div>
      )}
      {comparisonResult?.status === 'failed' && <Alert>Comparison unavailable: {comparisonResult.error_message}</Alert>}
      {notRequested.length > 0 && <p className="text-xs text-beige-500">Not requested: {notRequested.join(', ')}.</p>}

      {!comparing && !supporting('technical') && technicalBlock}
      {!comparing && !(t && !supporting('technical')) && marketData && (
        <Card title="Price history (validated)" id="prices">
          <PriceChart bars={marketData.bars} currency={marketData.currency} />
        </Card>
      )}
      {!comparing && !supporting('fundamental') && fundamentalBlock}
      {!comparing && !supporting('news') && newsBlock}
      {!comparing && riskBlock}
      {supportingShown && (
        <details id="supporting" className="panel group scroll-mt-32">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-5 py-3.5 text-xs font-semibold uppercase tracking-[0.14em] text-beige-300">
            <span className="h-3 w-1 rounded-full bg-orange-500" />
            Supporting analyses (used by risk)
            <span className="ml-auto text-[11px] font-normal normal-case tracking-normal text-beige-500 group-open:hidden">click to open</span>
          </summary>
          <div className="space-y-6 border-t border-white/[0.06] p-5">
            <p className="text-sm text-beige-400">
              These ran because the risk analysis evaluates the combined findings of the other agents. You did not ask for them, so they are collapsed.
            </p>
            {supporting('technical') && technicalBlock}
            {supporting('fundamental') && fundamentalBlock}
            {supporting('news') && newsBlock}
          </div>
        </details>
      )}
      {!detailed && (t || f) && (
        <Card title="New to these terms?">
          <Glossary keys={['trend', 'rsi', 'macd', 'pe', 'roe', 'debt', 'stability', 'volatility', 'drawdown', 'var', 'beta']} />
        </Card>
      )}

      {marketData && !comparing && (
        <Card title="Price data quality" id="data-quality">
          <DataQualityCard prices={marketData} />
          <div className="tnum mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-beige-300" hidden={!detailed}>
            <span>Last close: <b className="text-beige-50">{num(marketData.summary.last_close)} {marketData.currency}</b></span>
            <span>Range: {marketData.summary.first_date} to {marketData.summary.last_date}</span>
            <span>Rows kept: {marketData.validation.output_rows}/{marketData.validation.input_rows}</span>
            <span>Issues found: {marketData.validation.issues.length}</span>
            <span>Coverage of requested period: {pct(marketData.validation.coverage_ratio, 0)}</span>
          </div>
        </Card>
      )}

      {!report && task.report?.limitations?.trim() && (
        <Card title="Data limitations and uncertainty" id="limitations">
          <ul className="list-disc space-y-1 pl-5 text-sm text-beige-300">
            {task.report.limitations.split('\n').filter(Boolean).map((l, i) => <li key={i}>{l.replace(/^- /, '')}</li>)}
          </ul>
        </Card>
      )}

      {!report && task.source_documents.length > 0 && (
        <Card title="Sources" id="sources">
          <ul className="space-y-1.5 text-sm">
            {task.source_documents.filter((s) => !['news', 'press_release'].includes(s.source_type)).map((s) => (
              <li key={s.source_id} className="flex flex-wrap justify-between gap-2">
                <span>
                  <Badge tone="muted" size="xs" className="mr-2">{label(s.source_type)}</Badge>
                  {s.source_url ? <a href={s.source_url} target="_blank" rel="noreferrer" className="text-orange-400 hover:underline">{s.title}</a> : s.title}
                </span>
                <span className="text-xs text-beige-500">retrieved {dateTime(s.retrieved_at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      </>}
      {task.status === 'Completed' && !comparing && (
        <SimilarCompanies ticker={task.ticker} market={task.market} period={task.requested_period} />
      )}
      </div>
    </div>
  )
}

// Sticky list of the report's sections; the one in view is highlighted
function TableOfContents({ items }) {
  const [active, setActive] = useState(items[0]?.[0])
  const ids = items.map(([id]) => id).join(',')
  useEffect(() => {
    if (!('IntersectionObserver' in window)) return
    const io = new IntersectionObserver(
      (entries) => {
        const vis = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
        if (vis[0]) setActive(vis[0].target.id)
      },
      { rootMargin: '-120px 0px -60% 0px' },
    )
    ids.split(',').forEach((id) => { const el = document.getElementById(id); if (el) io.observe(el) })
    return () => io.disconnect()
  }, [ids])
  return (
    <nav aria-label="Report sections" className="hidden lg:block">
      <div className="sticky top-24">
        <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-beige-500">On this page</p>
        <ul className="space-y-0.5 border-l border-white/[0.06]">
          {items.map(([id, name]) => (
            <li key={id}>
              <a href={`#${id}`} className={`-ml-px block border-l-2 px-3 py-1.5 text-sm transition-colors ${active === id ? 'border-orange-500 text-orange-200' : 'border-transparent text-beige-400 hover:text-beige-100'}`}>{name}</a>
            </li>
          ))}
        </ul>
      </div>
    </nav>
  )
}

// 4-5 numbers from the sections this request asked for, plus the risk level and reliability
function ExecutiveSummary({ id, plan, reportStatus, running, marketData, t, f, news, risk, cmp, roleOf, comparing }) {
  const wanted = (k) => roleOf[k] && roleOf[k] !== 'not_needed' && roleOf[k] !== 'supporting'
  const items = []
  if (comparing && cmp) {
    const row = (k) => cmp.rows.find((r) => r.key === k)
    const ret = row('period_return')
    cmp.companies.slice(0, 4).forEach((c) => {
      const v = ret?.values?.[c.ticker]
      items.push({ k: `${c.ticker} change (${cmp.period})`, v: typeof v === 'number' ? signedPct(v) : 'n/a', tone: typeof v === 'number' ? (v >= 0 ? 'up' : 'down') : null })
    })
    const lv = row('risk_level')
    if (lv) items.push({ k: 'Risk levels', v: cmp.companies.map((c) => `${c.ticker} ${lv.values[c.ticker] || 'n/a'}`).join(' · '), small: true })
  } else {
    const ms = marketData?.summary
    if (ms) {
      items.push({ k: 'Last close', v: `${num(ms.last_close)} ${marketData.currency || ''}` })
      items.push({ k: `Change (${ms.first_date} → ${ms.last_date})`, v: signedPct(ms.period_return), tone: ms.period_return >= 0 ? 'up' : 'down' })
    }
    const a = t?.analysis
    if (wanted('technical') && a) {
      items.push({ k: '20-day trend', v: a.ml_trend ? a.ml_trend.display : 'n/a' })
      items.push({ k: 'RSI (14)', v: a.latest?.rsi_14 == null ? 'n/a' : a.latest.rsi_14.toFixed(1) })
    }
    if (wanted('fundamental') && f) {
      const y = f.metrics.years.at(-1) || {}
      const val = f.metrics.valuation
      items.push({ k: 'P/E', v: val.pe_ratio == null ? 'not available' : num(val.pe_ratio), note: valuationNote(val) })
      items.push({ k: 'ROE', v: pct(y.roe) })
    }
    if (wanted('news') && news) items.push({ k: 'News sentiment', v: news.items?.length ? `${news.overall.label} (${news.overall.total})` : 'n/a' })
    if (wanted('risk') && risk) {
      items.push({ k: `Max drawdown (${ddWindow(risk.drawdown)})`, v: pct(risk.drawdown.max_drawdown), tone: 'down' })
      items.push({ k: `Volatility (${VOL_1Y})`, v: pct(risk.volatility.vol_1y) })
    }
  }
  const shown = items.slice(0, 5)
  return (
    <section id={id} className="panel scroll-mt-32 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-beige-300"><ClipboardList size={14} className="text-orange-400" />Executive summary</h2>
        <div className="flex flex-wrap items-center gap-2">
          {plan?.mode && <RouteChip mode={plan.mode} scope={plan.scope} />}
          {risk && <RiskBadge level={risk.overall_risk.level} />}
          {risk && <Badge tone={risk.reliability.level === 'High' ? 'up' : risk.reliability.level === 'Medium' ? 'warn' : 'down'}>Reliability: {risk.reliability.level}</Badge>}
          {reportStatus && <ReportBadge status={reportStatus} />}
        </div>
      </div>
      {plan?.scope && <p className="mt-2 text-sm text-beige-400">{plan.scope}</p>}
      {shown.length === 0 ? (
        <p className="mt-4 text-sm text-beige-500">{running ? 'Numbers appear here as the agents finish.' : 'No figures were produced for this request.'}</p>
      ) : (
        <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
          {shown.map((it) => (
            <div key={it.k} className="rounded-xl bg-white/[0.02] px-3 py-2.5 ring-1 ring-white/[0.05]">
              <dt className="truncate text-[11px] uppercase tracking-[0.08em] text-beige-500" title={it.k}>{it.k}</dt>
              <dd className={`tnum mt-1 font-semibold capitalize ${it.small ? 'text-sm' : 'text-lg'} ${it.tone === 'up' ? 'text-emerald-300' : it.tone === 'down' ? 'text-rose-300' : 'text-beige-50'}`}>{it.v}</dd>
              {it.note && <p className="mt-0.5 text-[11px] leading-snug text-beige-500">{it.note}</p>}
            </div>
          ))}
        </dl>
      )}
      {risk && (
        <p className="mt-3 text-sm text-beige-300">
          <b className={risk.conflicts.conflicts.length ? 'text-amber-200' : 'text-emerald-300'}>
            {disagreementText(risk.conflicts.conflicts.length, plan?.supervisor_conflicts?.length || 0)}
          </b>
          {risk.conflicts.conflicts.length || plan?.supervisor_conflicts?.length ? ' - see the risk section and the Supervisor timeline.' : '.'}
        </p>
      )}
    </section>
  )
}

const signedPct = (v) => (v == null ? 'n/a' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`)

const STEPS = [
  ['market_data', 'Market data', 'Fetching and validating prices'],
  ['technical_analysis', 'Technical analysis', 'Indicators and trend model'],
  ['fundamental_analysis', 'Fundamental analysis', 'Financial statements, peers and stability model (the slowest step)'],
  ['news_analysis', 'News & sentiment', 'Yahoo Finance headlines and press releases'],
  ['risk_analysis', 'Risk analysis', 'Volatility, drawdown, conflicts between agents and scenarios'],
]

// Shown while the agents run, so the page is never just blank
function Progress({ results }) {
  const firstPending = STEPS.findIndex(([key]) => !results[key])
  return (
    <Card title="Research in progress">
      <p className="mb-4 text-sm text-beige-300">This usually takes around a minute. Results appear here as each agent finishes.</p>
      <ol className="space-y-3">
        {STEPS.map(([key, name, text], idx) => {
          const status = results[key]?.status
          const state = status === 'completed' ? 'done' : status === 'failed' ? 'failed' : idx === firstPending ? 'running' : 'waiting'
          return (
            <li key={key} className="flex items-center gap-3">
              <span className="grid h-6 w-6 shrink-0 place-items-center">
                {state === 'running' ? (
                  <span className="h-5 w-5 animate-spin rounded-full border-2 border-white/10 border-t-orange-500" />
                ) : (
                  <span className={`grid h-5 w-5 place-items-center rounded-full text-[11px] font-bold ${state === 'done' ? 'bg-orange-500 text-ink-950' : state === 'failed' ? 'bg-rose-500/80 text-white' : 'border border-white/10 text-beige-500'}`}>
                    {state === 'done' ? '✓' : state === 'failed' ? '!' : ''}
                  </span>
                )}
              </span>
              <span>
                <span className={`block text-sm font-medium ${state === 'waiting' ? 'text-beige-500' : 'text-beige-50'}`}>{name}</span>
                <span className="block text-xs text-beige-400">{text}</span>
              </span>
            </li>
          )
        })}
      </ol>
    </Card>
  )
}

function FundamentalSummary({ f }) {
  const i = f.interpretation
  const v = f.metrics.valuation
  const latest = f.metrics.years.at(-1) || {}
  return (
    <Card
      title="Fundamental analysis"
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <StabilityBadge stability={f.metrics.stability_model} />
          <Badge tone={assessmentTone[i.overall_assessment] || 'muted'} className="font-semibold capitalize">
            {label(i.overall_assessment)} · {i.confidence} confidence
          </Badge>
        </div>
      }
    >
      <p className="text-beige-200">{i.summary}</p>
      <StabilityNote s={f.metrics.stability_model} />
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
        <Tile label="P/E" value={v.pe_ratio == null && v.unavailable_reason ? 'not available' : mult(v.pe_ratio)} />
        <Tile label="P/B" value={v.pb_ratio == null && v.unavailable_reason ? 'not available' : mult(v.pb_ratio)} />
        <Tile label="ROE" value={pct(latest.roe)} />
        <Tile label="Net margin" value={pct(latest.net_margin)} />
        <Tile label="Debt/Equity" value={mult(latest.debt_to_equity)} />
        <Tile label="Revenue growth" value={pct(latest.revenue_growth)} />
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <ListBlock title="Strengths" items={i.strengths} tone="text-emerald-400" />
        <ListBlock title="Concerns" items={i.concerns} tone="text-rose-400" />
      </div>
      <p className="mt-4 text-xs text-beige-500">
        Interpretation written by: {f.generated_by === 'rule-based' ? 'rule-based fallback (no Gemini key or Gemini failed)' : f.generated_by}. Numbers are calculated from provider data, not by the model. {f.disclaimer}
      </p>
      {f.ungrounded_numbers?.length > 0 && (
        <div className="mt-2">
          <Alert kind="warning">
            The generated text mentions numbers that don't match any calculated metric ({f.ungrounded_numbers.join(', ')}). Rely on
            the tables.
          </Alert>
        </div>
      )}
    </Card>
  )
}

function FundamentalDetails({ f }) {
  const i = f.interpretation
  const years = f.metrics.years.slice(-5)
  const pc = f.peer_comparison
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Card title={`Financial metrics (${f.metrics.currency || ''})`} className="lg:col-span-2">
        {years.length === 0 ? (
          <p className="text-sm text-beige-400">No annual statements available.</p>
        ) : (
          <div className="-mx-5 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-beige-400">
                  <th className="px-5 py-2">Metric</th>
                  {years.map((y) => (
                    <th key={y.period_end} className="px-3 py-2 text-right">
                      FY {y.period_end}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {METRIC_ROWS.map(([name, key, fmt]) => (
                  <tr key={key}>
                    <td className="px-5 py-1.5 text-beige-300">{name}</td>
                    {years.map((y) => (
                      <td key={y.period_end} className="px-3 py-1.5 text-right font-mono text-beige-50">
                        {fmt(y[key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-xs text-beige-500">
          Valuation uses price {num(f.metrics.valuation.price)} {f.metrics.valuation.price_currency} and{' '}
          {f.metrics.valuation.eps_basis || 'no EPS'}.
          {valuationNote(f.metrics.valuation) && <> P/E and P/B: {valuationNote(f.metrics.valuation)}.</>}
        </p>
      </Card>

      <Card title="Analysis">
        <dl className="space-y-3 text-sm">
          {[
            ['Revenue and earnings', i.revenue_and_earnings],
            ['Profitability', i.profitability],
            ['Financial stability', i.financial_stability],
            ['Valuation', i.valuation],
            ['Historical performance', i.historical_performance],
          ].map(([t, text]) => (
            <div key={t}>
              <dt className="font-semibold text-beige-100">{t}</dt>
              <dd className="text-beige-300">{text}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card title="Peer comparison">
        <p className="mb-3 text-sm text-beige-300">{i.peer_comparison}</p>
        {pc?.peers?.length > 0 && (
          <>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-beige-400">
                  <th className="py-1">Metric</th>
                  <th className="py-1 text-right">Company</th>
                  <th className="py-1 text-right">Peer median</th>
                  <th className="py-1 text-right">Position</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {pc.comparisons.map((c) => {
                  const fmt = ['pe_ratio', 'pb_ratio', 'debt_to_equity'].includes(c.metric) ? mult : pct
                  return (
                    <tr key={c.metric}>
                      <td className="py-1.5 text-beige-300">{PEER_METRIC_NAMES[c.metric] || label(c.metric)}</td>
                      <td className="py-1.5 text-right font-mono">{fmt(c.company_value)}</td>
                      <td className="py-1.5 text-right font-mono">{fmt(c.peer_median)}</td>
                      <td className="py-1.5 text-right text-xs">{label(c.position)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-beige-500">
              Peers: {pc.peers.map((p) => p.ticker).join(', ')}. {pc.note}
            </p>
          </>
        )}
      </Card>
    </div>
  )
}

function Tile({ label: l, value }) {
  return (
    <div className="rounded-xl bg-white/[0.02] px-3 py-2 ring-1 ring-white/[0.05]">
      <p className="text-xs text-beige-400">{l}</p>
      <p className="tnum font-semibold text-beige-50">{value}</p>
    </div>
  )
}

function ListBlock({ title, items, tone }) {
  return (
    <div>
      <p className={`mb-1 text-sm font-semibold ${tone}`}>{title}</p>
      {items?.length ? (
        <ul className="list-disc space-y-0.5 pl-5 text-sm text-beige-300">
          {items.map((s, k) => (
            <li key={k}>{s}</li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-beige-500">None identified</p>
      )}
    </div>
  )
}

function TechnicalSection({ t, detailed, name }) {
  const a = t.analysis
  const i = t.interpretation
  const simple = technicalSimple(a, name)
  return (
    <ModeHeight className="space-y-6">
      <Card
        title="Technical analysis"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <TrendBadge trend={a.ml_trend} prefix="Last 20 days" />
            {detailed && <SignalBadge signal={i.overall_signal} confidence={i.confidence} prefix={`Indicators (${a.period})`} />}
          </div>
        }
      >
        {detailed ? <p className="text-beige-100">{i.summary}</p> : <SummaryCard data={simple} />}
        <div className="mt-4">{detailed ? <IndicatorTiles analysis={a} /> : <KeyTiles tiles={simple?.tiles} />}</div>
        <div className="mt-5 space-y-6">
          <TechnicalFigure series={a.series} conditions={a.conditions} currency={a.currency} ticker={t.ticker} />
          {detailed && <ReturnsHistogram series={a.series} ticker={t.ticker} />}
        </div>
        {detailed && (
          <p className="mt-2 text-xs text-beige-500">
            Window {a.analysis_start} to {a.analysis_end} ({a.bars_in_window} trading days); indicators warmed up on{' '}
            {a.bars_total} days of history. RSI 14 (Wilder), MACD 12/26/9, volatility = annualised std of daily log returns (252 days). Interpretation written by{' '}
            {t.generated_by === 'rule-based' ? 'rule-based fallback' : t.generated_by}. {t.disclaimer}
          </p>
        )}
        {t.ungrounded_numbers?.length > 0 && (
          <div className="mt-2">
            <Alert kind="warning">
              The explanation mentions numbers that don't match any calculated value ({t.ungrounded_numbers.join(', ')}).
              Rely on the tiles and chart.
            </Alert>
          </div>
        )}
      </Card>
      {detailed ? (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          <Card title="What the indicators show">
            <dl className="space-y-3 text-sm">
              {[
                ['Trend', i.trend],
                ['Moving averages', i.moving_averages],
                ['Momentum', i.momentum],
                ['Volatility', i.volatility],
              ].map(([k, v]) => (
                <div key={k}>
                  <dt className="font-semibold text-beige-100">{k}</dt>
                  <dd className="text-beige-300">{v}</dd>
                </div>
              ))}
            </dl>
            <div className="mt-4">
              <TrendDetails trend={a.trend} />
            </div>
          </Card>
          <Card title="Predefined technical conditions">
            <ConditionsTable conditions={a.conditions} />
          </Card>
        </div>
      ) : (
        <Card title="Signals present now"><ConditionsTable conditions={a.conditions.filter((c) => c.status === 'met')} /></Card>
      )}
    </ModeHeight>
  )
}

function StabilityNote({ s }) {
  if (!s) return null
  if (!s.available)
    return <p className="mt-2 text-xs text-beige-500">Financial stability model not applied: {s.reason}.</p>
  return (
    <p className="mt-2 text-sm text-beige-300">
      <b className="text-beige-100">Financial stability model:</b> {s.display.toLowerCase()} - distress-risk score{' '}
      {Math.round(s.risk_probability * 100)}% (flagged at {Math.round(s.threshold * 100)}%), from debt, cash and liquidity
      ratios. {s.model.algorithm}, {(s.model.test_accuracy * 100).toFixed(1)}% test accuracy; trained on Taiwanese companies
      (1999-2009), so treat it as a warning light, not a rating.
      {s.imputed?.length > 0 && <span className="text-beige-500"> Missing inputs filled with typical values: {s.imputed.join(', ')}.</span>}
    </p>
  )
}

function FundamentalSimple({ f }) {
  const i = f.interpretation
  return (
    <Card title="In plain words">
      <dl className="grid gap-4 text-sm sm:grid-cols-2">
        {[
          ['Sales and profit', i.revenue_and_earnings],
          ['How profitable', i.profitability],
          ['Debt and stability', i.financial_stability],
          ['Compared with similar companies', i.peer_comparison],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="font-semibold text-beige-100">{k}</dt>
            <dd className="text-beige-300">{v}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}
