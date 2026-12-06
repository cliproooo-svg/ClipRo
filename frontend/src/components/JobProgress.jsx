import { useState } from 'react'
import { fmtDuration } from '../api.js'
import { IconBolt, IconCap, IconDownload, IconScissors, IconSpark, IconX } from './Icons.jsx'

const STEPS = [
  { id: 'download', label: 'Descărcare', icon: IconDownload },
  { id: 'transcribe', label: 'Subtitrări', icon: IconCap },
  { id: 'select', label: 'Selecție AI', icon: IconSpark },
  { id: 'render', label: 'Randare', icon: IconScissors },
]

const STEP_OF_STAGE = {
  queued: 0,
  download: 0,
  transcribe: 1,
  translate: 1,
  select: 2,
  render: 3,
  done: 4,
  error: -1,
  cancelled: -1,
}

export default function JobProgress({ job, onCancel, onNew }) {
  const [showLog, setShowLog] = useState(false)
  const active = job.status === 'queued' || job.status === 'running'
  const stepIndex = STEP_OF_STAGE[job.stage] ?? 0
  const progress = Math.max(0, Math.min(100, Number(job.progress) || 0))
  const logs = job.logs || []

  if (job.status === 'error') {
    return (
      <section className="progress-card error-card">
        <div className="progress-head">
          <div>
            <span className="eyebrow danger">Ceva nu a mers</span>
            <h2>Jobul s-a oprit</h2>
          </div>
          <span className="status-pill danger">Eroare</span>
        </div>
        <p className="progress-message">{job.message || job.error || 'Eroare necunoscută.'}</p>
        <div className="error-actions">
          <button className="btn ghost" onClick={onNew}>Începe din nou</button>
          <button className="btn subtle" onClick={() => setShowLog((value) => !value)}>
            {showLog ? 'Ascunde logul' : 'Vezi logul'}
          </button>
        </div>
        {showLog && (
          <pre className="log-box">{logs.slice(-40).join('\n') || 'Fără detalii.'}</pre>
        )}
      </section>
    )
  }

  if (job.status === 'cancelled') {
    return (
      <section className="progress-card">
        <div className="progress-head">
          <div>
            <span className="eyebrow">Anulat</span>
            <h2>Jobul a fost oprit</h2>
          </div>
          <button className="btn ghost" onClick={onNew}>Clip nou</button>
        </div>
        <p className="progress-message">Poți porni oricând alt clip.</p>
      </section>
    )
  }

  return (
    <section className={`progress-card${active ? ' is-running' : ' is-done'}`}>
      <div className="progress-head">
        <div>
          <span className="eyebrow">{active ? 'Se lucrează' : 'Finalizat'}</span>
          <h2>{job.title || 'Video YouTube'}</h2>
          <p className="progress-sub">
            {job.duration ? `${fmtDuration(job.duration)} sursă · ` : ''}
            {job.clip_total || job.clips?.length || 0} {(job.clip_total || job.clips?.length) === 1 ? 'clip' : 'clipuri'} · stil{' '}
            <strong>{job.style}</strong>
          </p>
        </div>
        <div className="progress-actions">
          {active && (
            <button className="btn subtle" onClick={onCancel}>
              <IconX width={15} height={15} /> Anulează
            </button>
          )}
          {!active && (
            <button className="btn ghost" onClick={onNew}>Clip nou</button>
          )}
        </div>
      </div>

      <div className="stepper">
        {STEPS.map((step, index) => {
          const Icon = step.icon
          const done = job.status === 'done' || index < stepIndex
          const current = active && index === stepIndex
          return (
            <div key={step.id} className={`step${done ? ' is-done' : ''}${current ? ' is-current' : ''}`}>
              <span className="step-icon"><Icon width={16} height={16} /></span>
              <span className="step-label">{step.label}</span>
              {index < STEPS.length - 1 && <span className="step-line" />}
            </div>
          )
        })}
      </div>

      <div className="progress-track" aria-hidden="true">
        <div className="progress-fill" style={{ width: `${active ? Math.max(4, progress) : 100}%` }} />
      </div>

      <div className="progress-foot">
        <span className="progress-message">
          {active ? job.message || 'Pregătesc…' : `Gata în ${fmtDuration(job.elapsed || 0)} · ${job.clips?.length || 0} ${job.clips?.length === 1 ? 'clip' : 'clipuri'}`}
        </span>
        <span className="progress-pct">{active ? `${Math.round(progress)}%` : '100%'}</span>
      </div>

      {active && logs.length > 0 && (
        <div className="live-log">
          <IconBolt width={14} height={14} />
          <span>{logs[logs.length - 1]}</span>
        </div>
      )}

      {logs.length > 0 && (
        <button className="log-toggle" onClick={() => setShowLog((value) => !value)}>
          {showLog ? 'Ascunde jurnalul' : 'Jurnal complet'}
        </button>
      )}
      {showLog && <pre className="log-box">{logs.join('\n')}</pre>}
    </section>
  )
}
