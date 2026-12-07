import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Activity,
  BrainCircuit,
  ChartNoAxesCombined,
  Gauge,
  RefreshCw,
  Search,
  ShieldAlert,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import api, { apiError } from '../api/client'

const TABS = [
  { id: 'threats', label: 'Threat Prediction', icon: ShieldAlert, endpoint: '/intrusion/threats' },
  { id: 'probability', label: 'Attack Probability Analysis', icon: ChartNoAxesCombined, endpoint: '/intrusion/probabilities' },
  { id: 'risk', label: 'Risk Scoring', icon: Gauge, endpoint: '/intrusion/risk-scores' },
  { id: 'forecast', label: 'Intrusion Forecasting', icon: Activity, endpoint: '/intrusion/forecast' },
]

const CLASS_COLORS = { BENIGN: '#34d399', ATTACK: '#fb7185' }
const CHART_STYLE = {
  background: '#0f1724',
  border: '1px solid #334155',
  borderRadius: 8,
  color: '#e2e8f0',
}

function EmptyState({ children }) {
  return (
    <div role="status" className="min-h-36 flex items-center justify-center rounded-lg border border-dashed border-soc-border px-6 text-center text-sm text-soc-muted">
      {children}
    </div>
  )
}

function PanelHeading({ title, description, action }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="text-base font-semibold text-soc-text">{title}</h2>
        {description && <p className="mt-1 text-xs text-soc-muted">{description}</p>}
      </div>
      {action}
    </div>
  )
}

function Metric({ label, value, detail }) {
  return (
    <div className="card min-w-0 p-4">
      <div className="text-[10px] uppercase tracking-wide text-soc-muted">{label}</div>
      <div className="mt-1 truncate text-xl font-semibold text-soc-text">{value}</div>
      {detail && <div className="mt-1 text-[11px] text-soc-muted">{detail}</div>}
    </div>
  )
}

function protocolLabel(protocol) {
  return ({ 1: 'ICMP', 6: 'TCP', 17: 'UDP', 58: 'ICMPv6' })[Number(protocol)] || String(protocol || 'Unknown')
}

function formatRiskScore(value) {
  const score = Number(value)
  return Number.isFinite(score) ? `${score.toFixed(1)}/10` : '—'
}

function RiskMeter({ value }) {
  const score = Math.max(0, Math.min(10, Number(value) || 0))
  return (
    <div
      role="meter"
      aria-label="Estimated risk score"
      aria-valuemin={0}
      aria-valuemax={10}
      aria-valuenow={score}
      aria-valuetext={`${formatRiskScore(score)} estimated risk`}
      className="mt-1 h-1.5 w-28 overflow-hidden rounded-full bg-soc-panel2"
    >
      <div className="h-full rounded-full bg-soc-accentBright" style={{ width: `${score * 10}%` }} />
    </div>
  )
}

function formatTimestamp(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

function formatTimestampUtc(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' })
}

function formatDay(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleDateString(undefined, { timeZone: 'UTC', month: 'short', day: 'numeric' })
}

function intrusionError(error, fallback) {
  const status = error?.response?.status
  if (status === 404) {
    return 'The Module 4 API route was not found. Verify the mentor backend is running with the current intrusion routes.'
  }
  if (status >= 500) {
    return `The Module 4 API could not process this request (HTTP ${status}). Check the backend service and retry.`
  }
  return apiError(error, fallback)
}

function ErrorNotice({ message, onRetry }) {
  return (
    <div className="rounded-lg border border-soc-danger/30 bg-soc-danger/10 px-4 py-3 text-sm text-soc-danger" role="alert">
      {message}
      {onRetry && <button className="ml-3 underline" onClick={onRetry}>Retry</button>}
    </div>
  )
}

function ModelNotice({ status }) {
  const reason = status?.model?.reason
  const text = reason === 'artifact_invalid'
    ? 'The local model artifact failed verification. Predictions are disabled until it is repaired.'
    : reason === 'configuration_invalid'
      ? 'The external model directory is not configured safely. Predictions are disabled.'
      : 'The approved Kaggle CICIDS2017 baseline is not currently available. No predictions are being fabricated.'
  return <EmptyState>{text}</EmptyState>
}

function ResultsTable({ items }) {
  return (
    <div className="max-h-[34rem] overflow-auto rounded-lg border border-soc-border">
      <table className="w-full min-w-[980px] text-left text-xs">
        <thead className="sticky top-0 bg-soc-panel2 text-[10px] uppercase tracking-wide text-soc-muted">
          <tr>
            <th className="px-3 py-2">Prediction</th>
            <th className="px-3 py-2">Source flow</th>
            <th className="px-3 py-2">Destination</th>
            <th className="px-3 py-2">Protocol</th>
            <th className="px-3 py-2 text-right">Packets</th>
            <th className="px-3 py-2 text-right">Attack probability</th>
            <th className="px-3 py-2">Flow last seen</th>
            <th className="px-3 py-2">Capture source</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-soc-border">
          {items.map((flow) => (
            <tr key={flow.flow_id} className="text-soc-text hover:bg-soc-panel2/50">
              <td className="px-3 py-2">
                <span className={`rounded px-2 py-1 text-[10px] font-semibold ${
                  flow.predicted_class === 'ATTACK'
                    ? 'bg-rose-400/10 text-rose-300'
                    : 'bg-emerald-400/10 text-emerald-300'
                }`}>
                  {flow.predicted_class || '—'}
                </span>
              </td>
              <td className="px-3 py-2 font-mono">{`${flow.source_ip || 'Unknown'}:${flow.source_port ?? 0}`}</td>
              <td className="px-3 py-2 font-mono">{`${flow.destination_ip || 'Unknown'}:${flow.destination_port ?? 0}`}</td>
              <td className="px-3 py-2">{protocolLabel(flow.protocol)}</td>
              <td className="px-3 py-2 text-right tabular-nums">{Number(flow.packet_count).toLocaleString()}</td>
              <td className="px-3 py-2 text-right tabular-nums">{(Number(flow.attack_probability) * 100).toFixed(2)}%</td>
              <td className="px-3 py-2 whitespace-nowrap">{formatTimestamp(flow.last_seen)}</td>
              <td className="px-3 py-2">{flow.capture_source || 'Unknown'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ProbabilityBreakdownTable({ items, histogram }) {
  const [query, setQuery] = useState('')
  const [classFilter, setClassFilter] = useState('all')
  const [sortOrder, setSortOrder] = useState('desc')

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return items
      .map((flow) => {
        const probability = Number(flow.attack_probability)
        const rangeIndex = Math.min(Math.floor(probability * 10), 9)
        return { ...flow, range: histogram?.[rangeIndex] }
      })
      .filter((flow) => {
        const searchText = `${flow.flow_id || ''} ${flow.predicted_class || ''} ${flow.range?.label || ''} ${(Number(flow.attack_probability) * 100).toFixed(2)}`.toLowerCase()
        return (!needle || searchText.includes(needle))
          && (classFilter === 'all' || flow.predicted_class === classFilter)
      })
      .sort((left, right) => (
        (Number(right.attack_probability) - Number(left.attack_probability))
        * (sortOrder === 'desc' ? 1 : -1)
      ))
  }, [classFilter, histogram, items, query, sortOrder])

  return (
    <section className="card space-y-3 p-4">
      <PanelHeading
        title="Probability-ranked flow breakdown"
        description="Rows are the returned scored flows; range totals are from the complete evaluated set."
      />
      <div className="grid gap-3 md:grid-cols-[minmax(220px,1fr)_180px_180px]">
        <label className="relative">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-soc-muted" />
          <input
            className="input pl-9"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search flow ID, class or range"
            aria-label="Search probability results"
          />
        </label>
        <select className="input" value={classFilter} onChange={(event) => setClassFilter(event.target.value)} aria-label="Filter probability results by predicted class">
          <option value="all">All predicted classes</option>
          <option value="ATTACK">ATTACK</option>
          <option value="BENIGN">BENIGN</option>
        </select>
        <select className="input" value={sortOrder} onChange={(event) => setSortOrder(event.target.value)} aria-label="Sort probability results">
          <option value="desc">Highest probability first</option>
          <option value="asc">Lowest probability first</option>
        </select>
      </div>
      {rows.length ? (
        <div className="max-h-[34rem] overflow-auto rounded-lg border border-soc-border">
          <table className="w-full min-w-[700px] text-left text-xs">
            <thead className="sticky top-0 bg-soc-panel2 text-[10px] uppercase tracking-wide text-soc-muted">
              <tr>
                <th className="px-3 py-2">Flow ID</th>
                <th className="px-3 py-2 text-right">Probability</th>
                <th className="px-3 py-2">Predicted class</th>
                <th className="px-3 py-2">Probability range</th>
                <th className="px-3 py-2 text-right">Flows in range</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-soc-border">
              {rows.map((flow) => (
                <tr key={flow.flow_id} className="text-soc-text hover:bg-soc-panel2/50">
                  <td className="px-3 py-2 font-mono" title={flow.flow_id}>{flow.flow_id || '—'}</td>
                  <td className="px-3 py-2 text-right font-semibold tabular-nums">{(Number(flow.attack_probability) * 100).toFixed(2)}%</td>
                  <td className="px-3 py-2">{flow.predicted_class || '—'}</td>
                  <td className="px-3 py-2">{flow.range?.label || 'Unavailable'}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{flow.range ? Number(flow.range.flow_count).toLocaleString() : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <EmptyState>No probability results match this search or class filter.</EmptyState>}
    </section>
  )
}

function RiskScoringTable({ items }) {
  return (
    <div className="max-h-[34rem] overflow-auto rounded-lg border border-soc-border">
      <table className="w-full min-w-[800px] text-left text-xs">
        <thead className="sticky top-0 bg-soc-panel2 text-[10px] uppercase tracking-wide text-soc-muted">
          <tr>
            <th className="px-3 py-2">Flow ID</th>
            <th className="px-3 py-2">Protocol</th>
            <th className="px-3 py-2">Last seen</th>
            <th className="px-3 py-2 text-right">Attack probability</th>
            <th className="px-3 py-2">Estimated risk score</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-soc-border">
          {items.map((flow) => (
            <tr key={flow.flow_id} className="text-soc-text hover:bg-soc-panel2/50">
              <td className="max-w-64 truncate px-3 py-3 font-mono" title={flow.flow_id}>{flow.flow_id || '—'}</td>
              <td className="px-3 py-3">{protocolLabel(flow.protocol)}</td>
              <td className="whitespace-nowrap px-3 py-3">{formatTimestamp(flow.last_seen)}</td>
              <td className="px-3 py-3 text-right tabular-nums">{(Number(flow.attack_probability) * 100).toFixed(2)}%</td>
              <td className="min-w-40 px-3 py-3">
                <div className="text-lg font-semibold leading-5 tabular-nums text-soc-text">
                  {formatRiskScore(flow.risk_score)}
                </div>
                <RiskMeter value={flow.risk_score} />
                <div className="mt-1 flex w-28 justify-between text-[9px] text-soc-muted">
                  <span>0</span><span>5</span><span>10</span>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function FlowFilters({
  query,
  setQuery,
  classFilter,
  setClassFilter,
  protocolFilter,
  setProtocolFilter,
  sortBy,
  setSortBy,
  items,
  minRisk,
  setMinRisk,
  maxRisk,
  setMaxRisk,
}) {
  const protocols = [...new Set(items.map((item) => protocolLabel(item.protocol)))].sort()
  return (
    <div className={`grid gap-3 md:grid-cols-2 ${minRisk !== undefined ? 'xl:grid-cols-6' : 'xl:grid-cols-4'}`}>
      <label className="relative">
        <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-soc-muted" />
        <input
          className="input pl-9"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search IP, flow ID or protocol"
          aria-label="Search evaluated flows"
        />
      </label>
      <select className="input" value={classFilter} onChange={(event) => setClassFilter(event.target.value)} aria-label="Filter by predicted class">
        <option value="all">All predictions</option>
        <option value="ATTACK">ATTACK</option>
        <option value="BENIGN">BENIGN</option>
      </select>
      <select className="input" value={protocolFilter} onChange={(event) => setProtocolFilter(event.target.value)} aria-label="Filter by protocol">
        <option value="all">All protocols</option>
        {protocols.map((protocol) => <option key={protocol} value={protocol}>{protocol}</option>)}
      </select>
      <select className="input" value={sortBy} onChange={(event) => setSortBy(event.target.value)} aria-label="Sort evaluated flows">
        <option value="risk-desc">Highest risk score</option>
        <option value="risk-asc">Lowest risk score</option>
        <option value="probability-desc">Highest attack probability</option>
        <option value="packets-desc">Most packets</option>
        <option value="newest">Most recently observed</option>
      </select>
      {minRisk !== undefined && (
        <>
          <label className="text-xs text-soc-muted">
            Minimum risk / 10
            <input className="input mt-1" type="number" min="0" max="10" step="0.1" value={minRisk} onChange={(event) => setMinRisk(event.target.value)} />
          </label>
          <label className="text-xs text-soc-muted">
            Maximum risk / 10
            <input className="input mt-1" type="number" min="0" max="10" step="0.1" value={maxRisk} onChange={(event) => setMaxRisk(event.target.value)} />
          </label>
        </>
      )}
    </div>
  )
}

function IntrusionPrediction() {
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedTab = searchParams.get('tab')
  const activeTab = TABS.some((tab) => tab.id === requestedTab) ? requestedTab : TABS[0].id
  const currentTab = TABS.find((tab) => tab.id === activeTab) || TABS[0]
  const [status, setStatus] = useState(null)
  const [statusLoading, setStatusLoading] = useState(true)
  const [statusError, setStatusError] = useState('')
  const [metrics, setMetrics] = useState(null)
  const [metricsError, setMetricsError] = useState('')
  const [metricsLoading, setMetricsLoading] = useState(false)
  const [payload, setPayload] = useState(null)
  const [dataLoading, setDataLoading] = useState(false)
  const [dataError, setDataError] = useState('')
  const [dataRefresh, setDataRefresh] = useState(0)
  const [query, setQuery] = useState('')
  const [classFilter, setClassFilter] = useState('all')
  const [protocolFilter, setProtocolFilter] = useState('all')
  const [sortBy, setSortBy] = useState('risk-desc')
  const [riskSortBy, setRiskSortBy] = useState('risk-desc')
  const [minRisk, setMinRisk] = useState('')
  const [maxRisk, setMaxRisk] = useState('')

  const loadStatus = useCallback(async () => {
    setStatusLoading(true)
    setStatusError('')
    try {
      const { data } = await api.get('/intrusion/status')
      setStatus(data)
    } catch (error) {
      setStatusError(intrusionError(error, 'Could not load intrusion model status.'))
    } finally {
      setStatusLoading(false)
    }
  }, [])

  useEffect(() => {
    loadStatus()
    const timer = window.setInterval(loadStatus, 30000)
    return () => window.clearInterval(timer)
  }, [loadStatus])

  useEffect(() => {
    if (!status?.model?.available) {
      setMetrics(null)
      setMetricsError('')
      setMetricsLoading(false)
      return undefined
    }
    let cancelled = false
    setMetricsLoading(true)
    setMetricsError('')
    api.get('/intrusion/model/metrics')
      .then(({ data }) => {
        if (!cancelled) setMetrics(data)
      })
      .catch((error) => {
        if (!cancelled) {
          setMetricsError(intrusionError(error, 'Model evaluation and calibration metadata is unavailable.'))
        }
      })
      .finally(() => {
        if (!cancelled) setMetricsLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [status?.model?.available, status?.model?.version])

  useEffect(() => {
    let cancelled = false
    const loadTab = async () => {
      setPayload(null)
      setDataError('')
      if (statusError) {
        setDataLoading(false)
        return
      }
      if (activeTab !== 'forecast' && !status?.model?.available) {
        setDataLoading(false)
        return
      }
      setDataLoading(true)
      try {
        const params = activeTab === 'threats' ? { limit: 200 } : (
          activeTab === 'forecast' ? undefined : { limit: 500 }
        )
        const { data } = await api.get(currentTab.endpoint, params ? { params } : undefined)
        if (!cancelled) setPayload(data)
      } catch (error) {
        if (!cancelled) {
          setDataError(intrusionError(error, 'Could not load Module 4 data.'))
        }
      } finally {
        if (!cancelled) setDataLoading(false)
      }
    }
    loadTab()
    return () => {
      cancelled = true
    }
  }, [activeTab, currentTab.endpoint, dataRefresh, status?.model?.available, statusError])

  const activateTab = (tab) => {
    const next = new URLSearchParams(searchParams)
    next.set('tab', tab)
    setSearchParams(next, { replace: true })
  }

  const items = payload?.items ?? []
  const analytics = payload?.analytics
  const filteredItems = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const minimum = activeTab !== 'risk' || minRisk === '' ? null : Number(minRisk)
    const maximum = activeTab !== 'risk' || maxRisk === '' ? null : Number(maxRisk)
    const matches = items.filter((flow) => {
      const searchText = [
        flow.source_ip,
        flow.destination_ip,
        flow.flow_id,
        protocolLabel(flow.protocol),
      ].join(' ').toLowerCase()
      return (!needle || searchText.includes(needle))
        && (classFilter === 'all' || flow.predicted_class === classFilter)
        && (protocolFilter === 'all' || protocolLabel(flow.protocol) === protocolFilter)
        && (minimum === null || Number(flow.risk_score) >= minimum)
        && (maximum === null || Number(flow.risk_score) <= maximum)
    })
    const sorters = {
      'risk-desc': (left, right) => Number(right.risk_score) - Number(left.risk_score),
      'risk-asc': (left, right) => Number(left.risk_score) - Number(right.risk_score),
      'probability-desc': (left, right) => Number(right.attack_probability) - Number(left.attack_probability),
      'packets-desc': (left, right) => Number(right.packet_count) - Number(left.packet_count),
      newest: (left, right) => new Date(right.last_seen) - new Date(left.last_seen),
    }
    const activeSort = activeTab === 'risk' ? riskSortBy : sortBy
    return matches.sort(sorters[activeSort] || sorters['risk-desc'])
  }, [activeTab, classFilter, items, maxRisk, minRisk, protocolFilter, query, riskSortBy, sortBy])
  const attackDistribution = analytics?.predicted_class_distribution
    ? [
      { name: 'BENIGN', count: analytics.predicted_class_distribution.BENIGN || 0 },
      { name: 'ATTACK', count: analytics.predicted_class_distribution.ATTACK || 0 },
    ]
    : []
  const thresholdReviewed = status?.risk_threshold_status === 'owner_reviewed'
    && payload?.risk_threshold_status === 'owner_reviewed'
  const activeRiskCategories = thresholdReviewed
    ? Object.entries(analytics?.risk_category_distribution || {}).map(([name, count]) => ({ name, count }))
    : []
  const forecastTimeline = [
    ...(payload?.history || []).map((point) => ({
      timestamp: point.timestamp,
      observed: point.high_risk_flows,
      forecast: null,
    })),
    ...(payload?.forecast || []).map((point) => ({
      timestamp: point.timestamp,
      observed: null,
      forecast: point.expected_high_risk_flows,
    })),
  ]
  const trafficHistory = payload?.traffic_history?.items || []
  const trafficTotals = trafficHistory.reduce((totals, point) => ({
    packets: totals.packets + Number(point.packet_count || 0),
    live: totals.live + Number(point.live_packet_count || 0),
    historical: totals.historical + Number(point.historical_packet_count || 0),
    other: totals.other + Number(point.other_packet_count || 0),
  }), { packets: 0, live: 0, historical: 0, other: 0 })

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-soc-text">
            <BrainCircuit className="text-soc-accentBright" size={24} />
            Intrusion Prediction
          </h1>
          <p className="mt-1 text-sm text-soc-muted">
            Model-scored flows and timestamped traffic from the existing packet database.
          </p>
        </div>
        <button
          className="btn-ghost inline-flex items-center gap-2"
          onClick={() => {
            setDataRefresh((value) => value + 1)
            loadStatus()
          }}
          disabled={statusLoading || dataLoading}
        >
          <RefreshCw size={14} className={statusLoading || dataLoading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      <details className="rounded-lg border border-soc-border bg-soc-panel px-3 py-2 text-xs text-soc-muted">
        <summary className="cursor-pointer font-medium text-soc-text">
          Model information <span className="ml-1 font-normal text-soc-muted">· CICIDS2017 benchmark estimates · not verified alerts</span>
        </summary>
        <p className="mt-2 max-w-4xl leading-relaxed">
          Probabilities are not validated against local traffic, and held-out benchmark performance was poor.
          Predictions are model estimates, not confirmed incidents; Module 4 does not create or modify security alerts.
        </p>
      </details>

      <div role="tablist" aria-label="Intrusion prediction sections" className="flex gap-2 overflow-x-auto border-b border-soc-border pb-2">
        {TABS.map((tab) => {
          const Icon = tab.icon
          const active = tab.id === activeTab
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              aria-controls={`intrusion-panel-${tab.id}`}
              onClick={() => activateTab(tab.id)}
              className={`inline-flex shrink-0 items-center gap-2 rounded-lg border px-3 py-2 text-sm transition-colors ${
                active
                  ? 'border-soc-accent/40 bg-soc-accent/10 text-soc-accentBright'
                  : 'border-transparent text-soc-muted hover:border-soc-border hover:bg-soc-panel2 hover:text-soc-text'
              }`}
            >
              <Icon size={15} />
              {tab.label}
            </button>
          )
        })}
      </div>

      <section id={`intrusion-panel-${activeTab}`} role="tabpanel" className="space-y-4">
        {statusLoading && !status && <EmptyState>Loading model and dataset status…</EmptyState>}
        {statusError && <ErrorNotice message={statusError} onRetry={loadStatus} />}
        {dataLoading && <EmptyState>Loading real packet and model data…</EmptyState>}
        {dataError && <ErrorNotice message={dataError} onRetry={() => setDataRefresh((value) => value + 1)} />}

        {!statusLoading && !statusError && activeTab !== 'forecast' && !status?.model?.available && (
          <ModelNotice status={status} />
        )}

        {!dataLoading && !dataError && activeTab === 'threats' && status?.model?.available && payload && (
          <div className="space-y-4">
            <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
              <Metric label="Supported flows evaluated" value={(payload.total_flows ?? 0).toLocaleString()} />
              <Metric label="Flows in ranked table" value={(payload.returned_flows ?? items.length).toLocaleString()} detail="Highest benchmark attack probabilities" />
              <Metric label="Predicted ATTACK" value={(analytics?.predicted_class_distribution?.ATTACK ?? 0).toLocaleString()} />
              <Metric label="Predicted BENIGN" value={(analytics?.predicted_class_distribution?.BENIGN ?? 0).toLocaleString()} />
              <Metric label="Unsupported packets" value={(payload.unsupported_packets ?? 0).toLocaleString()} detail="Excluded from flow scoring" />
            </section>

            <div className="grid gap-4 xl:grid-cols-2">
              <section className="card min-w-0 space-y-3 p-4">
                <PanelHeading
                  title="Predicted class distribution"
                  description="Counts cover all supported flows evaluated by this request, not just table rows."
                />
                {attackDistribution.length && payload.total_flows > 0 ? (
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={attackDistribution} dataKey="count" nameKey="name" innerRadius={62} outerRadius={94} paddingAngle={3}>
                          {attackDistribution.map((entry) => <Cell key={entry.name} fill={CLASS_COLORS[entry.name]} />)}
                        </Pie>
                        <Tooltip contentStyle={CHART_STYLE} formatter={(value) => [Number(value).toLocaleString(), 'Evaluated flows']} />
                        <Legend />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                ) : <EmptyState>No supported flows were available for model scoring.</EmptyState>}
              </section>

              <section className="card min-w-0 space-y-3 p-4">
                <PanelHeading
                  title="Scored flows by last-seen day"
                  description="Retrospective scoring grouped by each stored flow's actual last_seen timestamp; predictions are not persisted."
                />
                {analytics?.prediction_trend?.length ? (
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={analytics.prediction_trend} margin={{ left: 4, right: 12, bottom: 8 }}>
                        <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                        <XAxis dataKey="timestamp" tickFormatter={formatDay} stroke="#8fa3b8" tick={{ fontSize: 10 }} />
                        <YAxis allowDecimals={false} stroke="#8fa3b8" tick={{ fontSize: 10 }} />
                        <Tooltip contentStyle={CHART_STYLE} labelFormatter={(value) => formatTimestampUtc(value)} formatter={(value, name) => [Number(value).toLocaleString(), name]} />
                        <Legend />
                        <Line type="monotone" dataKey="benign_predictions" name="BENIGN estimates" stroke={CLASS_COLORS.BENIGN} dot={false} />
                        <Line type="monotone" dataKey="attack_predictions" name="ATTACK estimates" stroke={CLASS_COLORS.ATTACK} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : <EmptyState>No supported flows with usable timestamps are available for a trend.</EmptyState>}
              </section>
            </div>

            <section className="card space-y-3 p-4">
              <PanelHeading
                title="Evaluated packet flows"
                description={`Showing searchable returned rows from ${payload.total_flows ?? 0} evaluated flows. These model classifications are not verified alerts.`}
              />
              <FlowFilters
                query={query}
                setQuery={setQuery}
                classFilter={classFilter}
                setClassFilter={setClassFilter}
                protocolFilter={protocolFilter}
                setProtocolFilter={setProtocolFilter}
                sortBy={sortBy}
                setSortBy={setSortBy}
                items={items}
              />
              {filteredItems.length
                ? <ResultsTable items={filteredItems} />
                : <EmptyState>No returned flows match these filters.</EmptyState>}
            </section>
          </div>
        )}

        {!dataLoading && !dataError && activeTab === 'probability' && status?.model?.available && payload && (
          <div className="space-y-4">
            <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
              <Metric label="Flows evaluated" value={(analytics?.evaluated_flow_count ?? 0).toLocaleString()} />
              <Metric label="Mean probability" value={analytics?.probability_summary?.mean == null ? '—' : `${(analytics.probability_summary.mean * 100).toFixed(2)}%`} />
              <Metric label="Median probability" value={analytics?.probability_summary?.median == null ? '—' : `${(analytics.probability_summary.median * 100).toFixed(2)}%`} />
              <Metric label="Minimum probability" value={analytics?.probability_summary?.minimum == null ? '—' : `${(analytics.probability_summary.minimum * 100).toFixed(2)}%`} />
              <Metric label="Maximum probability" value={analytics?.probability_summary?.maximum == null ? '—' : `${(analytics.probability_summary.maximum * 100).toFixed(2)}%`} />
            </section>

            <section className="card space-y-4 p-4">
              <PanelHeading
                title="Attack probability distribution"
                description="Histogram uses all supported flows evaluated; each bar is a 10-point probability range."
              />
              {analytics?.probability_histogram?.some((bin) => bin.flow_count > 0) ? (
                <div className="h-80">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.probability_histogram} margin={{ left: 4, right: 12, bottom: 8 }}>
                      <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                      <XAxis dataKey="label" stroke="#8fa3b8" tick={{ fontSize: 10 }} />
                      <YAxis allowDecimals={false} stroke="#8fa3b8" tick={{ fontSize: 10 }} label={{ value: 'Evaluated flows', angle: -90, position: 'insideLeft', fill: '#8fa3b8', fontSize: 11 }} />
                      <Tooltip contentStyle={CHART_STYLE} formatter={(value) => [Number(value).toLocaleString(), 'Evaluated flows']} />
                      <Legend />
                      <Bar dataKey="flow_count" name="Evaluated flows" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : <EmptyState>No scored flows are available for probability analysis.</EmptyState>}
              {analytics?.probability_histogram?.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[600px] text-left text-xs">
                    <thead className="text-[10px] uppercase tracking-wide text-soc-muted">
                      <tr><th className="pb-2">Probability range</th><th className="pb-2 text-right">Flows</th><th className="pb-2 text-right">Share of evaluated set</th></tr>
                    </thead>
                    <tbody className="divide-y divide-soc-border">
                      {analytics.probability_histogram.map((bin) => (
                        <tr key={bin.label} className="text-soc-text">
                          <td className="py-2">{bin.label}</td>
                          <td className="py-2 text-right tabular-nums">{Number(bin.flow_count).toLocaleString()}</td>
                          <td className="py-2 text-right tabular-nums">{analytics.evaluated_flow_count ? `${(bin.flow_count / analytics.evaluated_flow_count * 100).toFixed(2)}%` : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <div className="grid gap-4 xl:grid-cols-2">
              <section className="card min-w-0 space-y-3 p-4">
                <PanelHeading
                  title="Probability by predicted class"
                  description="Groups are model predictions at the 0.50 decision threshold, not ground-truth labels."
                />
                {analytics?.evaluated_flow_count > 0 && analytics?.probability_by_predicted_class?.length ? (
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.probability_by_predicted_class} margin={{ left: 4, right: 12 }}>
                        <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                        <XAxis dataKey="predicted_class" stroke="#8fa3b8" />
                        <YAxis domain={[0, 1]} tickFormatter={(value) => `${Math.round(value * 100)}%`} stroke="#8fa3b8" />
                        <Tooltip contentStyle={CHART_STYLE} formatter={(value, name) => [name === 'mean_attack_probability' ? `${(Number(value) * 100).toFixed(2)}%` : Number(value).toLocaleString(), name === 'mean_attack_probability' ? 'Mean attack probability' : 'Flow count']} />
                        <Legend />
                        <Bar dataKey="mean_attack_probability" name="Mean attack probability" fill="#a78bfa" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : <EmptyState>No class-level probability comparison is available.</EmptyState>}
              </section>

              <section className="card min-w-0 space-y-3 p-4">
                <PanelHeading title="Calibration and evaluation limits" description="Metadata from the existing model metrics endpoint." />
                {metricsLoading && <EmptyState>Loading model evaluation metadata…</EmptyState>}
                {metricsError && <ErrorNotice message={metricsError} />}
                {!metricsLoading && !metricsError && metrics && (
                  <div className="space-y-3 text-sm text-soc-muted">
                    <div className="grid grid-cols-2 gap-3">
                      <Metric label="Calibration method" value={metrics.calibration?.method || 'Not reported'} />
                      <Metric label="Calibration partition" value={metrics.calibration?.scope || 'Not reported'} />
                      <Metric label="Local validation" value={metrics.local_validation || status.local_validation || 'Not validated'} />
                      <Metric label="Model version" value={metrics.model_version || status.model?.version || '—'} />
                    </div>
                    <div className="rounded-lg border border-amber-400/30 bg-amber-400/10 p-3 text-xs leading-relaxed text-amber-100">
                      Sigmoid calibration was fitted on a weekday-separated Kaggle partition. Local packet-flow calibration has not been validated, and held-out performance was poor; probabilities are benchmark estimates only.
                    </div>
                    {metrics.evaluation && (
                      <p className="text-xs">
                        Held-out ROC-AUC {Number(metrics.evaluation.roc_auc).toFixed(4)} · PR-AUC {Number(metrics.evaluation.pr_auc).toFixed(4)} · Brier {Number(metrics.evaluation.brier_score).toFixed(4)}.
                      </p>
                    )}
                  </div>
                )}
              </section>
            </div>

            <ProbabilityBreakdownTable items={items} histogram={analytics?.probability_histogram} />
          </div>
        )}

        {!dataLoading && !dataError && activeTab === 'risk' && status?.model?.available && payload && (
          <div className="space-y-4">
            <section className="grid grid-cols-2 gap-3 xl:grid-cols-4">
              <Metric label="Risk score formula" value="Probability × 10" detail="Example: 0.50 → 5.0/10" />
              <Metric label="Average estimated risk" value={analytics?.risk_score_summary?.mean == null ? '—' : formatRiskScore(analytics.risk_score_summary.mean)} detail="Across all evaluated flows" />
              <Metric label="Maximum estimated risk" value={analytics?.risk_score_summary?.maximum == null ? '—' : formatRiskScore(analytics.risk_score_summary.maximum)} detail="Across all evaluated flows" />
              <Metric label="Flows in risk analysis" value={(analytics?.evaluated_flow_count ?? 0).toLocaleString()} />
            </section>

            {!thresholdReviewed && (
              <div className="rounded-lg border border-soc-border bg-soc-panel px-3 py-2 text-xs text-soc-muted" role="note">
                Numerical scores are benchmark estimates, not severity labels. Low / Medium / High thresholds remain unapproved and are not applied.
              </div>
            )}

            <div className="grid gap-4 xl:grid-cols-2">
              <section className="card min-w-0 space-y-3 p-4">
                <PanelHeading title="Risk score distribution" description="All evaluated flows grouped into one-point ranges on a 0–10 scale." />
                {analytics?.risk_score_histogram?.some((bin) => bin.flow_count > 0) ? (
                  <div className="h-80">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.risk_score_histogram} margin={{ left: 4, right: 12 }}>
                        <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                        <XAxis dataKey="label" stroke="#8fa3b8" tick={{ fontSize: 10 }} label={{ value: 'Estimated risk score (out of 10)', position: 'insideBottom', offset: -2, fill: '#8fa3b8', fontSize: 11 }} />
                        <YAxis allowDecimals={false} stroke="#8fa3b8" tick={{ fontSize: 10 }} label={{ value: 'Evaluated flows', angle: -90, position: 'insideLeft', fill: '#8fa3b8', fontSize: 11 }} />
                        <Tooltip contentStyle={CHART_STYLE} formatter={(value) => [Number(value).toLocaleString(), 'Evaluated flows']} />
                        <Legend />
                        <Bar dataKey="flow_count" name="Evaluated flows" fill="#fbbf24" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : <EmptyState>No scored flows are available for risk analysis.</EmptyState>}
              </section>

              <section className="card min-w-0 space-y-3 p-4">
                <PanelHeading title="Mean risk score by protocol" description="Protocol-level mean score and evaluated flow count from the full scored set." />
                {analytics?.protocol_comparison?.length ? (
                  <div className="h-80">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.protocol_comparison} margin={{ left: 4, right: 12 }}>
                        <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                        <XAxis dataKey="protocol" tickFormatter={protocolLabel} stroke="#8fa3b8" />
                        <YAxis yAxisId="score" domain={[0, 10]} tickFormatter={(value) => Number(value).toFixed(1)} stroke="#fbbf24" label={{ value: 'Mean risk score (/10)', angle: -90, position: 'insideLeft', fill: '#fbbf24', fontSize: 10 }} />
                        <YAxis yAxisId="flows" orientation="right" allowDecimals={false} stroke="#38bdf8" label={{ value: 'Evaluated flows', angle: 90, position: 'insideRight', fill: '#38bdf8', fontSize: 10 }} />
                        <Tooltip contentStyle={CHART_STYLE} formatter={(value, name) => [name === 'mean_risk_score' ? formatRiskScore(value) : Number(value).toLocaleString(), name === 'mean_risk_score' ? 'Mean risk score' : 'Flows']} />
                        <Legend />
                        <Bar yAxisId="score" dataKey="mean_risk_score" name="Mean risk score" fill="#fbbf24" radius={[4, 4, 0, 0]} />
                        <Bar yAxisId="flows" dataKey="flow_count" name="Flows" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : <EmptyState>No protocol-level flow data is available.</EmptyState>}
              </section>
            </div>

            {activeRiskCategories.length > 0 && (
              <section className="card space-y-3 p-4">
                <PanelHeading title="Owner-reviewed risk-band distribution" description="These qualitative bands are shown only after their thresholds are formally reviewed." />
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  {activeRiskCategories.map((category) => <Metric key={category.name} label={category.name} value={Number(category.count).toLocaleString()} />)}
                </div>
              </section>
            )}

            <section className="card space-y-3 p-4">
              <PanelHeading title="Highest-risk evaluated flows" description="Risk is calculated from each flow's actual model probability. Sort and filter the returned scored flows below." />
              <FlowFilters
                query={query}
                setQuery={setQuery}
                classFilter={classFilter}
                setClassFilter={setClassFilter}
                protocolFilter={protocolFilter}
                setProtocolFilter={setProtocolFilter}
                sortBy={riskSortBy}
                setSortBy={setRiskSortBy}
                items={items}
                minRisk={minRisk}
                setMinRisk={setMinRisk}
                maxRisk={maxRisk}
                setMaxRisk={setMaxRisk}
              />
              {filteredItems.length
                ? <RiskScoringTable items={filteredItems.slice(0, 20)} />
                : <EmptyState>No returned flows match these risk, search or protocol filters.</EmptyState>}
            </section>
          </div>
        )}

        {!dataLoading && !dataError && activeTab === 'forecast' && payload && (
          <div className="space-y-4">
            {trafficHistory.length > 0 && (
              <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
                <Metric label="Stored packets in window" value={trafficTotals.packets.toLocaleString()} />
                <Metric label="Live-capture packets" value={trafficTotals.live.toLocaleString()} />
                <Metric label="Historical-import packets" value={trafficTotals.historical.toLocaleString()} />
                <Metric label="Other-source packets" value={trafficTotals.other.toLocaleString()} />
                <Metric label="Days with packet records" value={trafficHistory.length.toLocaleString()} />
              </section>
            )}
            <section className="card min-w-0 space-y-3 p-4">
              <PanelHeading
                title="Observed packet traffic"
                description={`Actual records grouped by UTC day from network_packets over the latest ${payload.traffic_history?.window_days ?? 30} days. No missing-day values are synthesized.`}
              />
              {trafficHistory.length ? (
                <div className="h-80">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={trafficHistory} margin={{ left: 4, right: 12, bottom: 8 }}>
                      <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                      <XAxis dataKey="timestamp" tickFormatter={formatDay} stroke="#8fa3b8" tick={{ fontSize: 10 }} />
                      <YAxis yAxisId="packets" allowDecimals={false} stroke="#8fa3b8" label={{ value: 'Stored packet records', angle: -90, position: 'insideLeft', fill: '#8fa3b8', fontSize: 11 }} />
                      <Tooltip contentStyle={CHART_STYLE} labelFormatter={(value) => formatTimestampUtc(value)} formatter={(value, name) => [Number(value).toLocaleString(), name]} />
                      <Legend />
                      <Bar yAxisId="packets" dataKey="historical_packet_count" name="Historical-import packets" stackId="traffic" fill="#38bdf8" />
                      <Bar yAxisId="packets" dataKey="live_packet_count" name="Live-capture packets" stackId="traffic" fill="#34d399" />
                      <Bar yAxisId="packets" dataKey="other_packet_count" name="Other-source packets" stackId="traffic" fill="#a78bfa" />
                      <Line yAxisId="packets" type="monotone" dataKey="packet_count" name="Total stored packets" stroke="#fbbf24" dot={false} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              ) : <EmptyState>No timestamped packet records were found in the selected database window.</EmptyState>}
            </section>

            <section className="card space-y-3 p-4">
              <PanelHeading title="High-risk flow forecast" description="Future values are shown only when the backend forecast API confirms approved risk thresholds and sufficient continuous capture history." />
              {payload.available && forecastTimeline.length ? (
                <>
                  <div className="h-80">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={forecastTimeline} margin={{ left: 4, right: 12, bottom: 8 }}>
                        <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                        <XAxis dataKey="timestamp" tickFormatter={formatTimestampUtc} stroke="#8fa3b8" tick={{ fontSize: 9 }} />
                        <YAxis allowDecimals stroke="#8fa3b8" />
                        <Tooltip contentStyle={CHART_STYLE} labelFormatter={(value) => formatTimestampUtc(value)} />
                        <Legend />
                        <Line type="monotone" dataKey="observed" name="Observed model-scored high-risk flows" stroke="#38bdf8" dot={false} />
                        <Line type="monotone" dataKey="forecast" name="Forecast expected high-risk flows" stroke="#fb7185" strokeDasharray="5 4" dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <p className="text-xs text-soc-muted">
                    {payload.message} Walk-forward backtest MAE {Number(payload.backtest?.mae).toFixed(3)}, RMSE {Number(payload.backtest?.rmse).toFixed(3)}. This is not a forecast of confirmed attacks.
                  </p>
                </>
              ) : (
                <div className="space-y-3">
                  <EmptyState>{payload.message || 'Forecast unavailable: the backend did not confirm model readiness and sufficient historical coverage.'}</EmptyState>
                  <p className="text-xs text-soc-muted">
                    {payload.reason === 'risk_thresholds_pending_review'
                      ? 'Reason: risk bands are not approved, so no high-risk forecast is produced.'
                      : payload.reason === 'insufficient_history' || payload.reason === 'insufficient_continuous_history'
                        ? `Reason: historical coverage is insufficient (${payload.covered_hours ?? 0} of ${payload.required_hours ?? 0} required monitored hours).`
                        : `Forecast status: ${payload.reason || 'unavailable'}.`}
                  </p>
                </div>
              )}
            </section>
          </div>
        )}
      </section>
    </div>
  )
}

export default IntrusionPrediction
