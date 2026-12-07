import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Activity,
  GitBranch,
  RefreshCw,
  ShieldAlert,
  Waypoints,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
import { useAuth } from '../context/AuthContext'
import Alerts from './Alerts.jsx'
import {
  AnomalyClassificationPanel,
  SuspiciousActivityPanel,
} from '../components/AnomalyInsights.jsx'

const CHART_COLORS = ['#38bdf8', '#34d399', '#fbbf24', '#a78bfa', '#fb7185', '#22d3ee', '#94a3b8']

const TABS = [
  { id: 'behavior', label: 'Network Behavior Analysis', permission: 'network.view', icon: Activity },
  { id: 'suspicious', label: 'Suspicious Activity Detection', permission: 'alerts.view', icon: ShieldAlert },
  { id: 'patterns', label: 'Pattern Recognition', permission: 'network.view', icon: GitBranch },
  { id: 'classification', label: 'Anomaly Classification', permission: 'alerts.view', icon: Waypoints },
]

const RANGES = [
  { value: '24', label: '24 hours', hours: 24, bucket: 'hour' },
  { value: '168', label: '7 days', hours: 168, bucket: 'hour' },
  { value: '720', label: '30 days', hours: 720, bucket: 'day' },
  { value: 'all', label: 'All history', hours: null, bucket: 'day' },
]

function formatBytes(value) {
  const bytes = Number(value) || 0
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(2)} KB`
  return `${bytes} B`
}

function EmptyState({ children }) {
  return (
    <div className="min-h-36 flex items-center justify-center rounded-lg border border-dashed border-soc-border px-6 text-center text-sm text-soc-muted">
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

function NetworkBehaviorAnalysis({ canAnalyze }) {
  const [summary, setSummary] = useState(null)
  const [behavior, setBehavior] = useState(null)
  const [protocols, setProtocols] = useState(null)
  const [directions, setDirections] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [updatedAt, setUpdatedAt] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const requests = [
        api.get('/network/summary'),
        api.get('/network/behavior', { params: { page: 1, page_size: 50 } }),
      ]
      if (canAnalyze) {
        requests.push(api.get('/network/protocols'), api.get('/network/directions'))
      }
      const [summaryResult, behaviorResult, protocolResult, directionResult] = await Promise.all(requests)
      setSummary(summaryResult.data)
      setBehavior(behaviorResult.data)
      setProtocols(protocolResult?.data ?? null)
      setDirections(directionResult?.data ?? null)
      setUpdatedAt(new Date())
    } catch (err) {
      setError(apiError(err, 'Could not load network behavior from the traffic database.'))
    } finally {
      setLoading(false)
    }
  }, [canAnalyze])

  useEffect(() => {
    load()
    const timer = window.setInterval(load, 30000)
    return () => window.clearInterval(timer)
  }, [load])

  if (!summary && error) {
    return (
      <div className="space-y-4">
        <PanelHeading title="Network Behavior Analysis" description="Packet metadata from the existing Network Traffic database." />
        <div className="rounded-lg border border-soc-danger/30 bg-soc-danger/10 px-4 py-3 text-sm text-soc-danger" role="alert">
          {error}
          <button className="ml-3 underline" onClick={load}>Retry</button>
        </div>
      </div>
    )
  }

  if (loading && !summary) {
    return <EmptyState>Loading network behavior from stored packet metadata...</EmptyState>
  }

  return (
    <div className="space-y-5">
      <PanelHeading
        title="Network Behavior Analysis"
        description={`Packet metadata from the existing Network Traffic database${updatedAt ? ` · Updated ${updatedAt.toLocaleTimeString()}` : ''}`}
        action={
          <button className="btn-ghost inline-flex items-center gap-2" onClick={load} disabled={loading}>
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        }
      />
      {error && (
        <div className="rounded-lg border border-soc-danger/30 bg-soc-danger/10 px-4 py-3 text-sm text-soc-danger" role="alert">
          {error}
        </div>
      )}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Metric label="Packets stored" value={(summary?.total_packets ?? 0).toLocaleString()} />
        <Metric label="Traffic volume" value={formatBytes(summary?.total_bytes)} />
        <Metric label="Live capture packets" value={(summary?.live_packet_count ?? 0).toLocaleString()} />
        <Metric label="Historical packets" value={(summary?.historical_packet_count ?? 0).toLocaleString()} />
      </div>

      {summary?.total_packets === 0 && (
        <EmptyState>No network traffic data available. Start packet collection from the Traffic Monitor tab.</EmptyState>
      )}

      {canAnalyze && summary?.total_packets > 0 && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <section className="card p-4 min-w-0">
            <PanelHeading title="Protocol distribution" description="Counts are derived from stored packet metadata." />
            {protocols?.protocols?.length ? (
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={protocols.protocols} layout="vertical" margin={{ left: 8, right: 20 }}>
                    <CartesianGrid stroke="#243244" strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" stroke="#8fa3b8" tick={{ fontSize: 11 }} />
                    <YAxis dataKey="protocol" type="category" width={90} stroke="#8fa3b8" tick={{ fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{ background: '#0f1724', border: '1px solid #334155', borderRadius: 8 }}
                      formatter={(value) => [Number(value).toLocaleString(), 'Packets']}
                    />
                    <Bar dataKey="packet_count" fill="#38bdf8" radius={[0, 5, 5, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : <EmptyState>No protocol data is available.</EmptyState>}
          </section>
          <section className="card p-4">
            <PanelHeading title="Traffic direction" description="Direction estimates use local interface addresses." />
            <div className="mt-4 grid grid-cols-3 gap-3">
              {['incoming', 'outgoing', 'unknown'].map((direction) => (
                <div key={direction} className="rounded-lg bg-soc-panel2 p-3">
                  <div className="text-[11px] uppercase tracking-wide text-soc-muted">{direction}</div>
                  <div className="mt-1 text-xl font-semibold text-soc-text">
                    {(directions?.packet_counts?.[direction] ?? 0).toLocaleString()}
                  </div>
                  <div className="mt-1 text-xs text-soc-muted">
                    {formatBytes(directions?.traffic_bytes?.[direction])}
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      <section className="card p-4">
        <PanelHeading
          title="Communication behavior"
          description="Aggregated source/destination tuples from stored packet records, including frequency, bytes and observation times."
        />
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[980px] text-left text-xs">
            <thead className="text-[10px] uppercase tracking-wide text-soc-muted">
              <tr>
                <th className="pb-2 pr-4">Source IP</th>
                <th className="pb-2 pr-4">Destination IP</th>
                <th className="pb-2 pr-4">Source port</th>
                <th className="pb-2 pr-4">Destination port</th>
                <th className="pb-2 pr-4">Protocol</th>
                <th className="pb-2 pr-4">Packets</th>
                <th className="pb-2 pr-4">Traffic</th>
                <th className="pb-2 pr-4">First observed</th>
                <th className="pb-2">Last observed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-soc-border">
              {(behavior?.items ?? []).map((row, index) => (
                <tr key={`${row.source_ip}-${row.source_port}-${row.destination_ip}-${row.destination_port}-${row.protocol}-${index}`} className="text-soc-text">
                  <td className="py-2 pr-4 font-mono">{row.source_ip || 'Unavailable'}</td>
                  <td className="py-2 pr-4 font-mono">{row.destination_ip || 'Unavailable'}</td>
                  <td className="py-2 pr-4">{row.source_port ?? '—'}</td>
                  <td className="py-2 pr-4">{row.destination_port ?? '—'}</td>
                  <td className="py-2 pr-4" title={`Raw: ${row.raw_protocol || 'unknown'} · ${row.protocol_confidence || 'unknown'}`}>{row.protocol || 'Unknown'}</td>
                  <td className="py-2 pr-4">{Number(row.packet_count || 0).toLocaleString()}</td>
                  <td className="py-2 pr-4">{formatBytes(row.traffic_bytes)}</td>
                  <td className="py-2 pr-4 whitespace-nowrap text-soc-muted">{row.first_seen ? new Date(row.first_seen).toLocaleString() : 'Unavailable'}</td>
                  <td className="py-2 whitespace-nowrap text-soc-muted">{row.last_seen ? new Date(row.last_seen).toLocaleString() : 'Unavailable'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {loading && !behavior && <div className="py-6 text-center text-sm text-soc-muted">Loading communication behavior…</div>}
          {!loading && !error && !behavior?.items?.length && <div className="py-6 text-center text-sm text-soc-muted">No packet communication records are available.</div>}
        </div>
      </section>

      <section className="card p-4">
        <PanelHeading title="Latest packet metadata" description="Payload contents are not displayed or fetched." />
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[700px] text-left text-xs">
            <thead className="text-[10px] uppercase tracking-wide text-soc-muted">
              <tr>
                <th className="pb-2 pr-4">Time</th>
                <th className="pb-2 pr-4">Source</th>
                <th className="pb-2 pr-4">Destination</th>
                <th className="pb-2 pr-4">Protocol</th>
                <th className="pb-2 pr-4">Size</th>
                <th className="pb-2">Collection</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-soc-border">
              {(summary?.recent_packets ?? []).map((packet) => (
                <tr key={packet.id} className="text-soc-text">
                  <td className="py-2 pr-4 whitespace-nowrap text-soc-muted">
                    {packet.packet_timestamp ? new Date(packet.packet_timestamp).toLocaleString() : 'Unavailable'}
                  </td>
                  <td className="py-2 pr-4 font-mono">{packet.source_ip || 'Unavailable'}</td>
                  <td className="py-2 pr-4 font-mono">{packet.destination_ip || 'Unavailable'}</td>
                  <td className="py-2 pr-4">{packet.protocol || 'Unknown'}</td>
                  <td className="py-2 pr-4">{formatBytes(packet.packet_size)}</td>
                  <td className="py-2">{packet.capture_source === 'live_capture' ? 'Live' : 'Historical'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!summary?.recent_packets?.length && summary?.total_packets !== 0 && (
            <div className="py-6 text-center text-sm text-soc-muted">No recent packet metadata is available.</div>
          )}
        </div>
      </section>
    </div>
  )
}

function FlowGraph({ flows }) {
  const [selectedIp, setSelectedIp] = useState(null)
  const visibleFlows = flows.slice(0, 10)
  const sourceIps = [...new Set(visibleFlows.map((flow) => flow.source_ip))]
  const destinationIps = [...new Set(visibleFlows.map((flow) => flow.destination_ip))]
  const rowCount = Math.max(sourceIps.length, destinationIps.length)
  const height = Math.max(250, rowCount * 62 + 52)
  const rowY = (index, count) => 36 + (count === 1 ? (height - 72) / 2 : index * (height - 72) / (count - 1))
  const maxPackets = Math.max(...visibleFlows.map((flow) => flow.packet_count), 1)

  const selectedDetails = selectedIp
    ? flows.filter((flow) => flow.source_ip === selectedIp || flow.destination_ip === selectedIp)
    : []

  return (
    <div>
      {visibleFlows.length ? (
        <div className="overflow-x-auto">
          <svg
            viewBox={`0 0 1000 ${height}`}
            className="min-w-[760px] w-full"
            role="img"
            aria-label="Directed network communication flow graph"
          >
            <defs>
              <marker id="flow-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
                <path d="M0,0 L0,6 L8,3 z" fill="#38bdf8" />
              </marker>
            </defs>
            {visibleFlows.map((flow, index) => {
              const sourceIndex = sourceIps.indexOf(flow.source_ip)
              const destinationIndex = destinationIps.indexOf(flow.destination_ip)
              const y1 = rowY(sourceIndex, sourceIps.length)
              const y2 = rowY(destinationIndex, destinationIps.length)
              return (
                <path
                  key={`${flow.source_ip}-${flow.destination_ip}`}
                  d={`M 250 ${y1} C 430 ${y1}, 570 ${y2}, 750 ${y2}`}
                  fill="none"
                  stroke={CHART_COLORS[index % CHART_COLORS.length]}
                  strokeWidth={Math.max(1.5, (flow.packet_count / maxPackets) * 7)}
                  strokeOpacity="0.62"
                  markerEnd="url(#flow-arrow)"
                >
                  <title>{`${flow.source_ip} to ${flow.destination_ip}: ${flow.packet_count.toLocaleString()} packets`}</title>
                </path>
              )
            })}
            {sourceIps.map((ip, index) => {
              const y = rowY(index, sourceIps.length)
              return (
                <g
                  key={`source-${ip}`}
                  role="button"
                  tabIndex={0}
                  aria-label={`View source node ${ip}`}
                  onClick={() => setSelectedIp(ip)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') setSelectedIp(ip)
                  }}
                  className="cursor-pointer"
                >
                  <title>{`Source node ${ip}. Select for details.`}</title>
                  <text x="225" y={y + 4} textAnchor="end" fill="#cbd5e1" fontSize="13" fontFamily="monospace">{ip}</text>
                  <circle cx="250" cy={y} r={selectedIp === ip ? 10 : 7} fill="#38bdf8" stroke="#0f1724" strokeWidth="3" />
                </g>
              )
            })}
            {destinationIps.map((ip, index) => {
              const y = rowY(index, destinationIps.length)
              return (
                <g
                  key={`destination-${ip}`}
                  role="button"
                  tabIndex={0}
                  aria-label={`View destination node ${ip}`}
                  onClick={() => setSelectedIp(ip)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') setSelectedIp(ip)
                  }}
                  className="cursor-pointer"
                >
                  <title>{`Destination node ${ip}. Select for details.`}</title>
                  <circle cx="750" cy={y} r={selectedIp === ip ? 10 : 7} fill="#34d399" stroke="#0f1724" strokeWidth="3" />
                  <text x="775" y={y + 4} fill="#cbd5e1" fontSize="13" fontFamily="monospace">{ip}</text>
                </g>
              )
            })}
            <text x="250" y="18" textAnchor="middle" fill="#94a3b8" fontSize="11">SOURCE IP</text>
            <text x="750" y="18" textAnchor="middle" fill="#94a3b8" fontSize="11">DESTINATION IP</text>
          </svg>
        </div>
      ) : <EmptyState>No source-to-destination flows are available for this range.</EmptyState>}
      {selectedIp && (
        <div className="mt-3 rounded-lg border border-soc-border bg-soc-panel2 p-3 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono font-semibold text-soc-text">{selectedIp}</span>
            <button className="text-soc-accentBright hover:underline" onClick={() => setSelectedIp(null)}>Clear selection</button>
          </div>
          <div className="mt-2 text-soc-muted">
            Source packets: {selectedDetails.filter((flow) => flow.source_ip === selectedIp).reduce((sum, flow) => sum + flow.packet_count, 0).toLocaleString()}
            {' · '}
            Destination packets: {selectedDetails.filter((flow) => flow.destination_ip === selectedIp).reduce((sum, flow) => sum + flow.packet_count, 0).toLocaleString()}
            {' · '}
            Connected pairs: {selectedDetails.length}
          </div>
        </div>
      )}
    </div>
  )
}

function PatternRecognition() {
  const [range, setRange] = useState('all')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const selectedRange = RANGES.find((item) => item.value === range)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = { bucket: selectedRange.bucket }
      if (selectedRange.hours !== null) params.window_hours = selectedRange.hours
      const response = await api.get('/network/patterns', { params })
      setData(response.data)
    } catch (err) {
      setError(apiError(err, 'Could not load packet pattern aggregates.'))
    } finally {
      setLoading(false)
    }
  }, [selectedRange])

  useEffect(() => {
    load()
    const timer = window.setInterval(load, 30000)
    return () => window.clearInterval(timer)
  }, [load])

  const trend = useMemo(
    () => (data?.traffic_trend ?? []).map((item) => ({
      ...item,
      label: new Date(item.timestamp).toLocaleString([], {
        month: 'short',
        day: 'numeric',
        hour: selectedRange.bucket === 'hour' ? '2-digit' : undefined,
      }),
    })),
    [data, selectedRange.bucket],
  )

  return (
    <div className="space-y-5">
      <PanelHeading
        title="Pattern Recognition"
        description={`Aggregates are calculated from stored packet metadata in ${data?.data_source ?? 'the network traffic database'}.`}
        action={
          <div className="flex items-center gap-2">
            <select className="input w-auto" aria-label="Pattern analysis time range" value={range} onChange={(event) => setRange(event.target.value)}>
              {RANGES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
            <button className="btn-ghost inline-flex items-center gap-2" onClick={load} disabled={loading}>
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
              Refresh
            </button>
          </div>
        }
      />
      {error && (
        <div className="rounded-lg border border-soc-danger/30 bg-soc-danger/10 px-4 py-3 text-sm text-soc-danger" role="alert">
          {error}
        </div>
      )}
      {loading && !data ? (
        <EmptyState>Loading database-derived network patterns...</EmptyState>
      ) : data?.total_packets === 0 ? (
        <EmptyState>No network traffic data available. Start packet collection from the Traffic Monitor tab.</EmptyState>
      ) : data ? (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            <Metric label="Packets analyzed" value={data.total_packets.toLocaleString()} />
            <Metric label="Traffic analyzed" value={formatBytes(data.total_bytes)} />
            <Metric label="Time range" value={selectedRange.label} />
          </div>
          <div className="grid grid-cols-1 2xl:grid-cols-2 gap-4">
            <section className="card p-4 min-w-0">
              <PanelHeading title="Network communication flow" description="Direction and line weight represent source-to-destination packet counts. Select a node for details." />
              <div className="mt-3">
                <FlowGraph flows={data.flows ?? []} />
              </div>
            </section>
            <section className="card p-4 min-w-0">
              <PanelHeading title="Protocol distribution" description="Actual packet counts and share of the selected dataset." />
              {data.protocols?.length ? (
                <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_minmax(150px,0.8fr)] items-center gap-2">
                  <div className="h-64 min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={data.protocols} dataKey="packet_count" nameKey="protocol" innerRadius="48%" outerRadius="78%" paddingAngle={2}>
                          {data.protocols.map((item, index) => (
                            <Cell key={item.protocol} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{ background: '#0f1724', border: '1px solid #334155', borderRadius: 8 }}
                          formatter={(value, name, item) => [
                            `${Number(value).toLocaleString()} packets (${item.payload.packet_percentage}%)`,
                            name,
                          ]}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="space-y-2">
                    {data.protocols.map((item, index) => (
                      <div key={item.protocol} className="flex items-center justify-between gap-3 text-xs">
                        <span className="flex items-center gap-2 text-soc-muted">
                          <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: CHART_COLORS[index % CHART_COLORS.length] }} />
                          {item.protocol}
                        </span>
                        <span className="whitespace-nowrap text-soc-text">
                          {item.packet_count.toLocaleString()} · {item.packet_percentage}%
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : <EmptyState>No protocol data is available in this range.</EmptyState>}
            </section>
            <section className="card p-4 min-w-0">
              <PanelHeading title="Top communicating IPs" description="Source and destination packet counts, ranked by endpoint activity." />
              {data.top_ips?.length ? (
                <div className="mt-3 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.top_ips} layout="vertical" margin={{ left: 8, right: 20 }}>
                      <CartesianGrid stroke="#243244" strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" stroke="#8fa3b8" tick={{ fontSize: 11 }} />
                      <YAxis dataKey="ip" type="category" width={125} stroke="#8fa3b8" tick={{ fontSize: 10, fontFamily: 'monospace' }} />
                      <Tooltip
                        contentStyle={{ background: '#0f1724', border: '1px solid #334155', borderRadius: 8 }}
                        formatter={(value, name, item) => [
                          `${Number(value).toLocaleString()} (source ${item.payload.source_packets.toLocaleString()} / destination ${item.payload.destination_packets.toLocaleString()})`,
                          'Packets',
                        ]}
                      />
                      <Bar dataKey="packet_count" name="Endpoint packet activity" fill="#38bdf8" radius={[0, 5, 5, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : <EmptyState>No IP address metadata is available in this range.</EmptyState>}
            </section>
            <section className="card p-4 min-w-0">
              <PanelHeading title="Network traffic trend" description={`Packet activity grouped by ${selectedRange.bucket}.`} />
              {trend.length ? (
                <div className="mt-3 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trend} margin={{ left: 0, right: 14, top: 8, bottom: 4 }}>
                      <CartesianGrid stroke="#243244" strokeDasharray="3 3" />
                      <XAxis dataKey="label" stroke="#8fa3b8" tick={{ fontSize: 10 }} minTickGap={24} />
                      <YAxis stroke="#8fa3b8" tick={{ fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{ background: '#0f1724', border: '1px solid #334155', borderRadius: 8 }}
                        labelFormatter={(label) => label}
                        formatter={(value) => [Number(value).toLocaleString(), 'Packets']}
                      />
                      <Line type="monotone" dataKey="packet_count" name="Packets" stroke="#34d399" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : <EmptyState>No timestamped packets are available for this trend.</EmptyState>}
            </section>
          </div>
          <section className="card p-4">
            <PanelHeading title="Repeated communication patterns" description="Frequency counts are occurrences of stored packet records from the selected range." />
            {data.repeated_pairs?.length ? (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-xs">
                  <thead className="text-[10px] uppercase tracking-wide text-soc-muted">
                    <tr>
                      <th className="pb-2 pr-4">Source</th>
                      <th className="pb-2 pr-4">Destination</th>
                      <th className="pb-2 pr-4">Frequency</th>
                      <th className="pb-2 pr-4">Packets</th>
                      <th className="pb-2 pr-4">Protocols</th>
                      <th className="pb-2">Last observed</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-soc-border">
                    {data.repeated_pairs.map((pair) => (
                      <tr key={`${pair.source_ip}-${pair.destination_ip}`} className="text-soc-text">
                        <td className="py-2 pr-4 font-mono">{pair.source_ip}</td>
                        <td className="py-2 pr-4 font-mono">{pair.destination_ip}</td>
                        <td className="py-2 pr-4">{pair.packet_count.toLocaleString()} packet records</td>
                        <td className="py-2 pr-4">{pair.packet_count.toLocaleString()}</td>
                        <td className="py-2 pr-4">{pair.protocols?.join(', ') || 'Unknown'}</td>
                        <td className="py-2 whitespace-nowrap text-soc-muted">{pair.last_seen ? new Date(pair.last_seen).toLocaleString() : 'Unavailable'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState>No repeated source-destination pairs were found in this range.</EmptyState>}
          </section>
        </>
      ) : null}
    </div>
  )
}

function Metric({ label, value }) {
  return (
    <div className="card p-4 min-w-0">
      <div className="text-[10px] uppercase tracking-wide text-soc-muted">{label}</div>
      <div className="mt-1 truncate text-xl font-semibold text-soc-text">{value}</div>
    </div>
  )
}

export default function AnomalyDetection() {
  const { hasPermission } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const canAnalyze = hasPermission('network.analyze')
  const availableTabs = TABS.filter((tab) => hasPermission(tab.permission))
  const requestedTab = searchParams.get('tab')
  const activeTab = availableTabs.find((tab) => tab.id === requestedTab)?.id ?? availableTabs[0]?.id

  const activateTab = (tab) => {
    const next = new URLSearchParams(searchParams)
    next.set('tab', tab)
    setSearchParams(next, { replace: true })
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-soc-text">
            <Activity className="text-soc-accentBright" size={24} />
            Anomaly Detection
          </h1>
          <p className="mt-1 text-sm text-soc-muted">
            Review stored network behavior, rule-based alerts, communication patterns, and classifications.
          </p>
        </div>
      </div>

      <div role="tablist" aria-label="Anomaly detection sections" className="flex gap-2 overflow-x-auto border-b border-soc-border pb-2">
        {availableTabs.map((tab) => {
          const Icon = tab.icon
          const active = tab.id === activeTab
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              aria-controls={`anomaly-panel-${tab.id}`}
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

      <div id={`anomaly-panel-${activeTab}`} role="tabpanel">
        {activeTab === 'behavior' && <NetworkBehaviorAnalysis canAnalyze={canAnalyze} />}
        {activeTab === 'suspicious' && (
          <>
            <SuspiciousActivityPanel />
            <Alerts embedded />
          </>
        )}
        {activeTab === 'patterns' && <PatternRecognition />}
        {activeTab === 'classification' && <AnomalyClassificationPanel />}
      </div>
    </div>
  )
}
