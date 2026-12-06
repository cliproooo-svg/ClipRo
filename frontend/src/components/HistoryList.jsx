import { timeAgo } from '../api.js'
import { IconClock, IconTrash } from './Icons.jsx'

const STATUS_LABEL = {
  queued: 'În coadă',
  running: 'În lucru',
  done: 'Gata',
  error: 'Eroare',
  cancelled: 'Anulat',
}

export default function HistoryList({ jobs, activeId, onSelect, onDelete }) {
  return (
    <section className="side-card history-card">
      <div className="side-head">
        <h3>Istoric</h3>
        <span className="count-chip">{jobs.length}</span>
      </div>
      {jobs.length === 0 && (
        <p className="side-empty">Aici vor apărea clipurile tale, ca să le poți redeschide oricând.</p>
      )}
      <div className="history-list">
        {jobs.map((item) => (
          <div
            key={item.id}
            className={`history-item${item.id === activeId ? ' is-active' : ''}`}
            role="button"
            tabIndex={0}
            onClick={() => onSelect(item)}
            onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') onSelect(item) }}
          >
            <span className={`history-dot ${item.status}`} />
            <span className="history-body">
              <strong>{item.title || 'Video YouTube'}</strong>
              <small>
                {STATUS_LABEL[item.status] || item.status}
                {item.clips?.length ? ` · ${item.clips.length} ${item.clips.length === 1 ? 'clip' : 'clipuri'}` : ''}
                {' · '}{timeAgo(item.created_at)}
              </small>
            </span>
            <button
              type="button"
              className="icon-btn"
              title="Șterge jobul"
              aria-label={`Șterge ${item.title || 'job'}`}
              onClick={(event) => { event.stopPropagation(); onDelete(item) }}
            >
              <IconTrash width={15} height={15} />
            </button>
          </div>
        ))}
      </div>
      {jobs.length > 0 && (
        <div className="history-foot">
          <IconClock width={13} height={13} /> Fișierele stau în folderul <code>data/jobs</code>.
        </div>
      )}
    </section>
  )
}
