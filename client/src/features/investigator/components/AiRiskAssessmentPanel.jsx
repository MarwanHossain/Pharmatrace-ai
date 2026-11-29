// PharmaTrace AI — AI Decision Support Panel for Investigator Portal
import { useEffect, useState, useCallback } from 'react'
import { BrainCircuit, RefreshCw, AlertCircle, Info } from 'lucide-react'
import { Button, StatusBadge } from '../../../components/ui'
import * as investigatorApi from '../../../services/investigatorApi'

const RISK_STYLES = {
  CRITICAL: 'border-quarantine-line bg-quarantine-soft text-quarantine',
  HIGH: 'border-amber-line bg-amber-soft text-amber-ink',
  MEDIUM: 'border-blue-200 bg-blue-50 text-blue-800',
  LOW: 'border-emerald-200 bg-emerald-50 text-emerald-800'
}

export default function AiRiskAssessmentPanel({ entityType, entityId, packageSerial }) {
  const [assessment, setAssessment] = useState(null)
  const [aiHealth, setAiHealth] = useState(null)
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [scoring, setScoring] = useState(false)
  const [error, setError] = useState('')

  const loadLatest = useCallback(async () => {
    if (!entityType || !entityId) return
    setLoadingHistory(true)
    setError('')
    try {
      const [healthRes, list] = await Promise.all([
        investigatorApi.getAiHealth().catch(() => ({ ok: false, status: 'unreachable' })),
        investigatorApi.listAiAssessments(entityType, entityId).catch(() => [])
      ])
      setAiHealth(healthRes)
      setAssessment(Array.isArray(list) && list.length > 0 ? list[0] : null)
    } catch {
      // Non-blocking: prior assessments may not exist yet
      setAssessment(null)
    } finally {
      setLoadingHistory(false)
    }
  }, [entityType, entityId])

  useEffect(() => {
    loadLatest()
  }, [loadLatest])

  async function handleRequestAssessment() {
    if (scoring || !packageSerial) return
    setScoring(true)
    setError('')
    try {
      const result = await investigatorApi.requestAiAssessment(entityType, entityId)
      setAssessment(result)
    } catch (err) {
      setError(err.message || 'AI risk assessment service is currently unavailable.')
    } finally {
      setScoring(false)
    }
  }

  return (
    <div className="rounded-md border border-line bg-surface p-3.5 space-y-3" data-testid="ai-assessment-panel">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 flex-wrap">
          <BrainCircuit size={15} className="text-navy" aria-hidden="true" />
          <h3 className="text-xs font-bold uppercase tracking-wide text-navy">
            AI Risk Assessment · Decision Support
          </h3>
          {aiHealth && (
            <span
              data-testid="ai-health-badge"
              className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                aiHealth.ok
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-amber-line bg-amber-soft text-amber-ink'
              }`}
            >
              {aiHealth.ok ? 'AI Ready' : 'AI Unavailable'}
            </span>
          )}
        </div>
        <Button
          variant="secondary"
          size="sm"
          disabled={scoring || !packageSerial}
          onClick={handleRequestAssessment}
        >
          <RefreshCw size={12} className={scoring ? 'animate-spin mr-1' : 'mr-1'} aria-hidden="true" />
          {scoring ? 'Scoring...' : assessment ? 'Re-run AI Score' : 'Request AI Assessment'}
        </Button>
      </div>

      {!packageSerial && (
        <p className="text-xs text-muted">
          No serialized package is linked to this record. Link a package serial to run graph-enhanced AI scoring.
        </p>
      )}

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded border border-quarantine-line bg-quarantine-soft p-2.5 text-xs text-quarantine">
          <AlertCircle size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loadingHistory && !assessment && (
        <p className="text-xs text-muted">Loading prior AI assessments...</p>
      )}

      {assessment && (
        <div className="space-y-2.5 pt-1 border-t border-line">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-baseline gap-2">
              <span className="text-2xl font-bold text-navy id-text">{assessment.risk_score}</span>
              <span className="text-xs text-muted">/ 100</span>
              <span
                className={`rounded border px-2 py-0.5 text-[11px] font-bold uppercase ${RISK_STYLES[assessment.risk_level] || RISK_STYLES.LOW}`}
              >
                {assessment.risk_level}
              </span>
            </div>
            <div className="text-right text-[11px] text-muted">
              <div>Baseline (Tx-Only): <strong className="id-text">{assessment.baseline_risk_score ?? 0}/100</strong></div>
              <div className="font-mono">{assessment.model_name} v{assessment.model_version}</div>
            </div>
          </div>

          {Array.isArray(assessment.signals) && assessment.signals.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-muted">
                Detected ML &amp; Graph Signals
              </div>
              <ul className="space-y-1">
                {assessment.signals.map((sig, idx) => (
                  <li key={`${sig.code}-${idx}`} className="rounded border border-line bg-white p-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-navy">{sig.label}</span>
                      <StatusBadge status={sig.severity} />
                    </div>
                    <p className="mt-0.5 text-muted">{sig.description}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {assessment.persisted === false && (
            <div
              role="status"
              data-testid="ai-persistence-warning"
              className="rounded border border-amber-line bg-amber-soft px-2.5 py-1.5 text-[11px] text-amber-ink"
            >
              Advisory score computed live, but could not be persisted to MariaDB (check database INSERT privileges for <code>pharmatrace_app</code>).
            </div>
          )}

          <div className="flex items-start gap-1.5 pt-1 text-[11px] text-muted border-t border-line">
            <Info size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
            <span>
              {assessment.decision_support_notice ||
                'AI Decision Support only: probabilistic indicator intended to assist authorized investigators.'}
              {assessment.created_at && ` · Scored ${new Date(assessment.created_at).toLocaleString()}`}
              {assessment.persisted !== false && ' · Persisted in audit log'}
            </span>
          </div>
        </div>
      )}
    </div>
  )
}
