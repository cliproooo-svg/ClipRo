import { IconExternal, IconRefresh, IconSettings } from './Icons.jsx'

function platformClass(identifier) {
  return `postiz-platform postiz-${(identifier || 'other').replace(/[^a-z0-9-]/gi, '')}`
}

export default function PostizPanel({ status, loading, onRefresh, onSetup }) {
  const configured = Boolean(status?.configured)
  const connected = Boolean(status?.connected)
  const reachable = Boolean(status?.reachable)
  const integrations = status?.integrations || []
  const state = !configured ? 'off' : connected ? 'on' : 'warn'
  const label = !configured ? 'Neconfigurat' : connected ? 'Conectat' : reachable ? 'Cheie invalidă' : 'Offline'

  return (
    <section className="side-card postiz-card">
      <div className="side-head">
        <h3>Postiz</h3>
        <span className={`postiz-state ${state}`}>
          <i />
          {label}
        </span>
      </div>

      {loading && <p className="side-empty">Verific conexiunea Postiz…</p>}

      {!loading && !configured && (
        <>
          <p className="side-note postiz-copy">
            Trimite clipurile direct în Postiz pentru programare sau publicare pe TikTok, YouTube și alte canale.
          </p>
          <button className="btn small primary postiz-wide" type="button" onClick={onSetup}>
            <IconSettings width={15} height={15} /> Conectează Postiz
          </button>
        </>
      )}

      {!loading && configured && !reachable && (
        <>
          <p className="side-note postiz-copy postiz-error">{status?.error || 'Postiz nu răspunde.'}</p>
          <div className="postiz-row">
            <button className="btn small subtle" type="button" onClick={onRefresh}>
              <IconRefresh width={14} height={14} /> Reîncearcă
            </button>
            <button className="btn small ghost" type="button" onClick={onSetup}>
              Setări
            </button>
          </div>
        </>
      )}

      {!loading && configured && reachable && (
        <>
          <p className="side-note postiz-copy">
            {status?.organization?.name
              ? `Workspace: ${status.organization.name}`
              : 'Workspace Postiz conectat.'}
          </p>

          {integrations.length > 0 ? (
            <ul className="postiz-channels">
              {integrations.slice(0, 5).map((channel) => (
                <li key={channel.id}>
                  <span className={platformClass(channel.identifier)}>{channel.platform}</span>
                  <span className="postiz-channel-name">{channel.name}</span>
                  {channel.disabled && <span className="postiz-chip">oprit</span>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="postiz-empty">
              Nu ai încă niciun canal conectat în Postiz. Deschide Postiz și adaugă TikTok sau YouTube.
            </p>
          )}

          {status?.error && <p className="postiz-error">{status.error}</p>}

          <div className="postiz-row">
            <a className="btn small subtle" href={status?.ui_url || 'http://localhost:4007'} target="_blank" rel="noreferrer">
              <IconExternal width={14} height={14} /> Deschide Postiz
            </a>
            <button className="btn small ghost postiz-icon" type="button" onClick={onRefresh} title="Reîmprospătează">
              <IconRefresh width={14} height={14} /> Reîmprospătează
            </button>
            <button className="btn small ghost postiz-icon" type="button" onClick={onSetup} title="Setări Postiz">
              <IconSettings width={14} height={14} />
            </button>
          </div>
        </>
      )}
    </section>
  )
}
