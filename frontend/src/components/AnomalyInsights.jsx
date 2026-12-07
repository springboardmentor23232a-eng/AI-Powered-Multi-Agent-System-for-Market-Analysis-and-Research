import { useCallback, useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import api, { apiError } from '../api/client'
import { useAuth } from '../context/AuthContext'
import DataTable from './DataTable.jsx'

const CLASSIFICATIONS = ['Critical', 'High', 'Medium', 'Low', 'Benign']
const RISK_BADGE = {
  Critical: 'bg-soc-danger/20 text-soc-danger border-soc-danger/40',
  High: 'bg-soc-danger/10 text-soc-danger border-soc-danger/30',
  Medium: 'bg-soc-warning/10 text-soc-warning border-soc-warning/30',
  Low: 'bg-soc-cyan/10 text-soc-cyan border-soc-cyan/30',
  Benign: 'bg-soc-green/10 text-soc-green border-soc-green/30',
}
const STATUS_BADGE = {
  submitted: 'bg-soc-cyan/10 text-soc-cyan border-soc-cyan/30',
  action_required: 'bg-soc-warning/10 text-soc-warning border-soc-warning/30',
  dismissed: 'bg-soc-green/10 text-soc-green border-soc-green/30',
}

function Notice({ tone = 'error', children }) {
  const styles = tone === 'warning'
    ? 'border-soc-warning/30 bg-soc-warning/10 text-soc-warning'
    : tone === 'success'
      ? 'border-soc-green/30 bg-soc-green/10 text-soc-green'
      : 'border-soc-danger/30 bg-soc-danger/10 text-soc-danger'
  return <div role={tone === 'error' ? 'alert' : 'status'} className={`rounded-lg border px-4 py-3 text-sm ${styles}`}>{children}</div>
}

function Badge({ value, styles }) {
  return <span className={`badge ${styles[value] || 'border-soc-border bg-soc-panel2 text-soc-muted'}`}>{value || 'Unknown'}</span>
}

function dateLabel(value) {
  if (!value) return 'Unavailable'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Unavailable' : date.toLocaleString()
}

function PanelHeading({ title, description, onRefresh, loading }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="text-base font-semibold text-soc-text">{title}</h2>
        {description && <p className="mt-1 text-xs text-soc-muted">{description}</p>}
      </div>
      {onRefresh && (
        <button type="button" className="btn-ghost !px-3 !py-2" onClick={onRefresh} disabled={loading}>
          <RefreshCw size={15} className={loading ? 'animate-spin' : ''} /> Refresh
        </button>
      )}
    </div>
  )
}

export function SuspiciousActivityPanel() {
  const { user, hasPermission } = useAuth()
  const roles = new Set(user?.roles ?? [])
  const explicitPermission = (code) => user?.permissions?.includes(code) ?? false
  const canViewSignals = hasPermission('alerts.view') || hasPermission('audit.view')
  const canSubmit = roles.has('security_analyst') && explicitPermission('anomaly.reports.submit')
  const canReview = roles.has('team_lead') && explicitPermission('anomaly.reports.review')
  const canOversight = roles.has('administrator') && explicitPermission('anomaly.reports.oversight')
  const canViewReports = (
    (roles.has('security_analyst') || roles.has('team_lead'))
    && explicitPermission('anomaly.reports.view')
  ) || canOversight

  const [signals, setSignals] = useState(null)
  const [signalsLoading, setSignalsLoading] = useState(false)
  const [signalsError, setSignalsError] = useState('')
  const [reports, setReports] = useState(null)
  const [reportsLoading, setReportsLoading] = useState(false)
  const [reportsError, setReportsError] = useState('')
  const [reload, setReload] = useState(0)
  const [teams, setTeams] = useState([])
  const [teamsLoading, setTeamsLoading] = useState(false)
  const [teamsError, setTeamsError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitError, setSubmitError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [busyReportId, setBusyReportId] = useState(null)
  const [reviewText, setReviewText] = useState({})
  const [form, setForm] = useState({
    title: '',
    description: '',
    team_id: '',
    source_ip: '',
    destination_ip: '',
    related_anomaly_id: '',
    severity: 'Medium',
  })

  useEffect(() => {
    if (!canViewSignals) return undefined
    const controller = new AbortController()
    let active = true
    setSignalsLoading(true)
    setSignalsError('')
    api.get('/network/suspicious-activity', {
      params: { window_hours: 168, page: 1, page_size: 100 },
      signal: controller.signal,
    })
      .then(({ data }) => { if (active) setSignals(data) })
      .catch((error) => {
        if (active && error.code !== 'ERR_CANCELED') {
          setSignalsError(apiError(error, 'Could not load suspicious activity signals.'))
        }
      })
      .finally(() => { if (active) setSignalsLoading(false) })
    return () => { active = false; controller.abort() }
  }, [canViewSignals, reload])

  useEffect(() => {
    if (!canViewReports) return undefined
    const controller = new AbortController()
    let active = true
    setReportsLoading(true)
    setReportsError('')
    api.get('/network/suspicious-reports', {
      params: { page: 1, page_size: 50 },
      signal: controller.signal,
    })
      .then(({ data }) => { if (active) setReports(data) })
      .catch((error) => {
        if (active && error.code !== 'ERR_CANCELED') {
          setReportsError(apiError(error, 'Could not load reports for this account.'))
        }
      })
      .finally(() => { if (active) setReportsLoading(false) })
    return () => { active = false; controller.abort() }
  }, [canViewReports, reload])

  useEffect(() => {
    if (!canSubmit) return undefined
    const controller = new AbortController()
    let active = true
    setTeamsLoading(true)
    setTeamsError('')
    api.get('/teams', { signal: controller.signal })
      .then(({ data }) => { if (active) setTeams(Array.isArray(data) ? data : []) })
      .catch((error) => {
        if (active && error.code !== 'ERR_CANCELED') {
          setTeamsError(apiError(error, 'Could not load team memberships.'))
        }
      })
      .finally(() => { if (active) setTeamsLoading(false) })
    return () => { active = false; controller.abort() }
  }, [canSubmit])

  const submitReport = async (event) => {
    event.preventDefault()
    setSubmitting(true)
    setSubmitError('')
    setNotice('')
    const payload = {
      ...form,
      team_id: Number(form.team_id),
      source_ip: form.source_ip.trim() || null,
      destination_ip: form.destination_ip.trim() || null,
      related_anomaly_id: form.related_anomaly_id.trim() || null,
    }
    try {
      const { data } = await api.post('/network/suspicious-reports', payload)
      setNotice(`Report #${data.id} submitted to ${data.team_name}.`)
      setForm({
        title: '',
        description: '',
        team_id: '',
        source_ip: '',
        destination_ip: '',
        related_anomaly_id: '',
        severity: 'Medium',
      })
      setReload((current) => current + 1)
    } catch (error) {
      setSubmitError(apiError(error, 'Unable to submit the report.'))
    } finally {
      setSubmitting(false)
    }
  }

  const reviewReport = async (report, decision) => {
    const note = (reviewText[report.id] || '').trim()
    if (decision === 'dismiss' && !note) return
    setBusyReportId(report.id)
    setReportsError('')
    setNotice('')
    try {
      const path = decision === 'take_action' ? 'take-action' : 'dismiss'
      const payload = decision === 'take_action' ? { note: note || null } : { reason: note }
      await api.post(`/network/suspicious-reports/${report.id}/${path}`, payload)
      setNotice(`Report #${report.id} reviewed.`)
      setReload((current) => current + 1)
    } catch (error) {
      setReportsError(apiError(error, 'Unable to save the Team Lead decision.'))
    } finally {
      setBusyReportId(null)
    }
  }

  const signalColumns = [
    { key: 'rule_name', label: 'Signal', render: (row) => <div><div className="font-semibold text-soc-text">{row.rule_name || row.kind}</div><div className="font-mono text-[10px] text-soc-muted">{row.kind}</div></div> },
    { key: 'source_ip', label: 'Source IP', render: (row) => <span className="font-mono text-xs">{row.source_ip || '—'}</span> },
    { key: 'destination_ip', label: 'Destination IP', render: (row) => <span className="font-mono text-xs">{row.destination_ip || '—'}</span> },
    { key: 'detected_at', label: 'Detected', render: (row) => <span className="whitespace-nowrap text-xs">{dateLabel(row.detected_at)}</span> },
    { key: 'classification', label: 'Classification', render: (row) => <Badge value={row.classification} styles={RISK_BADGE} /> },
    { key: 'reason', label: 'Evidence / reason', render: (row) => <div className="min-w-64 max-w-lg text-xs text-soc-muted">{row.reason}</div> },
  ]

  return (
    <div className="space-y-5">
      <section className="card space-y-4 p-4 sm:p-5">
        <PanelHeading
          title="Detected Signals"
          description="Database-backed packet novelty, stored deterministic alerts, authentication failures, and recorded clearance denials. Signals are not proof of an attack."
          onRefresh={() => setReload((current) => current + 1)}
          loading={signalsLoading}
        />
        {signalsError && <Notice>{signalsError}</Notice>}
        {signals?.new_source_history?.available === false && (
          <Notice tone="warning">{signals.new_source_history.reason}</Notice>
        )}
        {signals?.truncated && (
          <Notice tone="warning">Some signal sources were capped: {(signals.truncated_sources || []).join(', ')}.</Notice>
        )}
        <DataTable
          columns={signalColumns}
          rows={signals?.items ?? []}
          loading={signalsLoading}
          empty={signalsError ? 'Signals are unavailable until the request succeeds.' : 'No suspicious signals were found in this time window.'}
        />
        <p className="text-xs text-soc-muted">{signals?.detection_notice || 'New source IPs are not considered malicious without corroborating evidence.'}</p>
      </section>

      {canSubmit && (
        <section className="card space-y-4 p-4 sm:p-5">
          <div>
            <h2 className="text-base font-semibold text-soc-text">Report Suspicious Activity</h2>
            <p className="mt-1 text-xs text-soc-muted">Reports can be sent only to teams you belong to. Team Leads review reports for teams they lead.</p>
          </div>
          {submitError && <Notice>{submitError}</Notice>}
          {notice && <Notice tone="success">{notice}</Notice>}
          {teamsError && <Notice>{teamsError}</Notice>}
          <form className="grid grid-cols-1 gap-3 md:grid-cols-2" onSubmit={submitReport}>
            <label className="text-xs text-soc-muted">Title<input className="input mt-1" required maxLength={200} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} /></label>
            <label className="text-xs text-soc-muted">Team<select className="input mt-1" required value={form.team_id} disabled={teamsLoading} onChange={(event) => setForm({ ...form, team_id: event.target.value })}><option value="">{teamsLoading ? 'Loading teams…' : 'Select a team you belong to'}</option>{teams.map((team) => <option key={team.id} value={team.id}>{team.team_name}</option>)}</select></label>
            <label className="text-xs text-soc-muted">Severity<select className="input mt-1" value={form.severity} onChange={(event) => setForm({ ...form, severity: event.target.value })}>{CLASSIFICATIONS.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
            <label className="text-xs text-soc-muted">Related signal ID (optional)<input className="input mt-1 font-mono" maxLength={160} value={form.related_anomaly_id} onChange={(event) => setForm({ ...form, related_anomaly_id: event.target.value })} placeholder="new-source:…" /></label>
            <label className="text-xs text-soc-muted">Source IP (optional)<input className="input mt-1 font-mono" maxLength={45} value={form.source_ip} onChange={(event) => setForm({ ...form, source_ip: event.target.value })} /></label>
            <label className="text-xs text-soc-muted">Destination IP (optional)<input className="input mt-1 font-mono" maxLength={45} value={form.destination_ip} onChange={(event) => setForm({ ...form, destination_ip: event.target.value })} /></label>
            <label className="text-xs text-soc-muted md:col-span-2">Description<textarea className="input mt-1 min-h-24" required maxLength={10000} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></label>
            <div className="md:col-span-2"><button type="submit" className="btn-primary" disabled={submitting || teamsLoading || teams.length === 0}>{submitting ? 'Submitting…' : 'Submit report'}</button>{!teamsLoading && !teams.length && <span className="ml-3 text-xs text-soc-muted">No team memberships are available for reporting.</span>}</div>
          </form>
        </section>
      )}

      {canViewReports && (
        <section className="card space-y-4 p-4 sm:p-5">
          <PanelHeading
            title={canOversight ? 'Administrative Report Oversight (Read Only)' : canReview ? 'Reports for Teams You Lead' : 'My Submitted Reports'}
            description={canOversight ? 'Administrative visibility is read-only.' : canReview ? 'The API returns only reports associated with teams you lead.' : 'The API returns only reports you submitted.'}
            onRefresh={() => setReload((current) => current + 1)}
            loading={reportsLoading}
          />
          {reportsError && <Notice>{reportsError}</Notice>}
          {notice && !canSubmit && <Notice tone="success">{notice}</Notice>}
          {reportsLoading && !reports && <div className="py-6 text-center text-sm text-soc-muted">Loading scoped reports…</div>}
          {!reportsLoading && !reportsError && reports?.items?.length === 0 && (
            <div className="py-6 text-center text-sm text-soc-muted">No reports are available for this account’s authorized scope.</div>
          )}
          <div className="space-y-3">
            {(reports?.items ?? []).map((report) => (
              <article key={report.id} className="rounded-lg border border-soc-border bg-soc-bg p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="font-semibold text-soc-text">#{report.id} · {report.title}</h3>
                    <p className="mt-1 whitespace-pre-wrap text-sm text-soc-muted">{report.description}</p>
                  </div>
                  <div className="flex gap-2"><Badge value={report.severity} styles={RISK_BADGE} /><Badge value={report.status} styles={STATUS_BADGE} /></div>
                </div>
                <dl className="mt-3 grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                  <div><dt className="text-soc-muted">Team</dt><dd className="text-soc-text">{report.team_name}</dd></div>
                  <div><dt className="text-soc-muted">Submitted by</dt><dd className="text-soc-text">{report.reporter_full_name || report.reporter_username}</dd></div>
                  <div><dt className="text-soc-muted">Source → destination</dt><dd className="font-mono text-soc-text">{report.source_ip || '—'} → {report.destination_ip || '—'}</dd></div>
                  <div><dt className="text-soc-muted">Submitted</dt><dd className="text-soc-text">{dateLabel(report.reported_at)}</dd></div>
                </dl>
                {report.decision && <p className="mt-3 text-xs text-soc-muted">Decision: {report.decision === 'take_action' ? 'Take Action' : 'Dismiss'} · {report.reviewer_full_name || report.reviewer_username} · {dateLabel(report.decided_at)}{report.decision_note ? ` · ${report.decision_note}` : ''}</p>}
                {canReview && report.status === 'submitted' && (
                  <div className="mt-3 space-y-2 border-t border-soc-border pt-3">
                    <label className="block text-xs text-soc-muted">Review note (required to dismiss)<textarea className="input mt-1 min-h-16" maxLength={4000} value={reviewText[report.id] || ''} onChange={(event) => setReviewText({ ...reviewText, [report.id]: event.target.value })} /></label>
                    <div className="flex gap-2">
                      <button type="button" className="btn-primary" disabled={busyReportId !== null} onClick={() => reviewReport(report, 'take_action')}>Take Action</button>
                      <button type="button" className="btn-danger" disabled={busyReportId !== null || !reviewText[report.id]?.trim()} onClick={() => reviewReport(report, 'dismiss')}>Dismiss</button>
                    </div>
                  </div>
                )}
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}

export function AnomalyClassificationPanel() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    setLoading(true)
    setError('')
    api.get('/network/anomaly-classifications', {
      params: { window_hours: 168, page: 1, page_size: 100 },
      signal: controller.signal,
    })
      .then(({ data: result }) => { if (active) setData(result) })
      .catch((requestError) => {
        if (active && requestError.code !== 'ERR_CANCELED') {
          setError(apiError(requestError, 'Could not load anomaly classifications.'))
        }
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false; controller.abort() }
  }, [reload])

  const columns = [
    { key: 'classification', label: 'Classification', render: (row) => <Badge value={row.classification} styles={RISK_BADGE} /> },
    { key: 'rule_name', label: 'Signal', render: (row) => <div><div className="font-semibold text-soc-text">{row.rule_name || row.kind}</div><div className="font-mono text-[10px] text-soc-muted">{row.kind}</div></div> },
    { key: 'source_ip', label: 'Source IP', render: (row) => <span className="font-mono text-xs">{row.source_ip || '—'}</span> },
    { key: 'destination_ip', label: 'Destination IP', render: (row) => <span className="font-mono text-xs">{row.destination_ip || '—'}</span> },
    { key: 'detected_at', label: 'Detected', render: (row) => <span className="whitespace-nowrap text-xs">{dateLabel(row.detected_at)}</span> },
    { key: 'classification_reason', label: 'Reason', render: (row) => <div className="min-w-56 max-w-lg text-xs">{row.classification_reason || row.reason}</div> },
    { key: 'recommended_action', label: 'Recommended action', render: (row) => <div className="min-w-56 max-w-lg text-xs text-soc-muted">{row.recommended_action}</div> },
    { key: 'evidence', label: 'Evidence', render: (row) => <div className="min-w-48 text-xs text-soc-muted">{row.evidence ? Object.entries(row.evidence).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value ?? '—'}`).join(' · ') : 'No additional evidence'}</div> },
  ]

  return (
    <div className="space-y-4">
      <PanelHeading
        title="Anomaly Classification"
        description="Deterministic classifications from stored packet alerts and security audit evidence; no severity is inferred from IP novelty alone."
        onRefresh={() => setReload((current) => current + 1)}
        loading={loading}
      />
      {error && <Notice>{error}</Notice>}
      {data && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {CLASSIFICATIONS.map((classification) => (
            <div key={classification} className="card p-3">
              <Badge value={classification} styles={RISK_BADGE} />
              <div className="mt-2 font-mono text-lg font-bold text-soc-text">{data.classification_counts?.[classification] ?? 0}</div>
            </div>
          ))}
        </div>
      )}
      <DataTable
        columns={columns}
        rows={data?.items ?? []}
        loading={loading}
        empty={error ? 'Classification data is unavailable until the request succeeds.' : 'No classified signals were found in the selected window.'}
      />
      <p className="text-xs text-soc-muted">{data?.detection_notice || 'Classification is heuristic and requires human review.'} Showing {data?.items?.length ?? 0} of {data?.total ?? 0} results.</p>
    </div>
  )
}
