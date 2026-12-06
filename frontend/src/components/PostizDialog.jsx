import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import {
  IconCheck, IconExternal, IconPlug, IconSend, IconSettings, IconX,
} from './Icons.jsx'

function localInputValue(date) {
  const pad = (value) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function defaultScheduleDate() {
  const date = new Date(Date.now() + 60 * 60 * 1000)
  date.setSeconds(0, 0)
  return localInputValue(date)
}

const PRIVACY_OPTIONS = [
  { id: 'PUBLIC_TO_EVERYONE', label: 'Public' },
  { id: 'MUTUAL_FOLLOW_FRIENDS', label: 'Prieteni reciproci' },
  { id: 'FOLLOWER_OF_CREATOR', label: 'Doar followeri' },
  { id: 'SELF_ONLY', label: 'Doar eu (privat)' },
]

const MODES = [
  { id: 'draft', label: 'Draft', note: 'Îl revizuiești în Postiz' },
  { id: 'schedule', label: 'Programează', note: 'Alegi data și ora' },
  { id: 'now', label: 'Publică acum', note: 'Iese imediat' },
]

export default function PostizDialog({
  open, clip, job, status, setupOnly, onClose, onSaved, onSent,
}) {
  const [view, setView] = useState('settings')
  const [url, setUrl] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [integrationId, setIntegrationId] = useState('')
  const [mode, setMode] = useState('draft')
  const [date, setDate] = useState(defaultScheduleDate)
  const [title, setTitle] = useState('')
  const [caption, setCaption] = useState('')
  const [privacy, setPrivacy] = useState('PUBLIC_TO_EVERYONE')
  const [comments, setComments] = useState(true)
  const [duet, setDuet] = useState(false)
  const [stitch, setStitch] = useState(false)
  const [madeWithAi, setMadeWithAi] = useState(false)
  const [uploadOnly, setUploadOnly] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  const integrations = status?.integrations || []
  const connected = Boolean(status?.connected)
  const selected = useMemo(
    () => integrations.find((item) => item.id === integrationId) || null,
    [integrations, integrationId],
  )
  const isTikTok = selected?.identifier === 'tiktok'
  const isYouTube = selected?.identifier === 'youtube' || selected?.identifier === 'youtube-shorts'

  useEffect(() => {
    if (!open) return
    setView(setupOnly || !status?.configured ? 'settings' : 'compose')
    setUrl(status?.url || 'http://127.0.0.1:4007')
    setApiKey('')
    setError('')
    setResult(null)
    setBusy(false)
    setMode('draft')
    setDate(defaultScheduleDate())
    setPrivacy('PUBLIC_TO_EVERYONE')
    setComments(true)
    setDuet(false)
    setStitch(false)
    setMadeWithAi(false)
    setUploadOnly(false)
    setIntegrationId('')
    setTitle(clip?.title || '')
    setCaption(clip?.caption || clip?.description || clip?.hook || '')
    // Reset only when the dialog opens or another clip is selected.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, clip?.id, setupOnly])

  useEffect(() => {
    if (!open) return undefined
    const onKey = (event) => {
      if (event.key === 'Escape' && !busy) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, busy, onClose])

  useEffect(() => {
    if (view !== 'compose' || integrationId) return
    const first = integrations.find((item) => !item.disabled) || integrations[0]
    if (first) setIntegrationId(first.id)
  }, [view, integrations, integrationId])

  if (!open) return null

  const saveSettings = async (event) => {
    event.preventDefault()
    setError('')
    if (!url.trim()) {
      setError('Pune adresa Postiz.')
      return
    }
    if (!apiKey.trim() && !status?.api_key_set) {
      setError('Pune cheia API din Postiz → Settings → Developers.')
      return
    }
    setBusy(true)
    try {
      const next = await api('/api/postiz/settings', {
        method: 'POST',
        body: JSON.stringify({ url: url.trim(), api_key: apiKey.trim() || null }),
      })
      onSaved(next)
      setApiKey('')
      if (next.connected && clip) {
        setView('compose')
      } else {
        setView('settings')
        if (!next.reachable) setError(next.error || 'Postiz nu răspunde la adresa dată.')
        else if (!next.connected) setError(next.error || 'Cheia API nu a fost acceptată.')
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const disconnect = async () => {
    if (!window.confirm('Deconectezi ClipRo de la Postiz? Cheia API salvată va fi ștearsă.')) return
    setBusy(true)
    setError('')
    try {
      const next = await api('/api/postiz/disconnect', { method: 'POST' })
      onSaved(next)
      setApiKey('')
      setView('settings')
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const publish = async (event) => {
    event.preventDefault()
    setError('')
    if (!clip || !job) {
      setError('Alege un clip din rezultate.')
      return
    }
    if (!integrationId) {
      setError('Alege canalul Postiz pe care vrei să trimiți clipul.')
      return
    }
    if (mode === 'schedule' && !date) {
      setError('Alege data și ora programării.')
      return
    }
    setBusy(true)
    try {
      const payload = {
        integration_id: integrationId,
        mode,
        caption: caption.trim(),
        title: title.trim(),
        privacy,
        allow_comments: comments,
        allow_duet: duet,
        allow_stitch: stitch,
        made_with_ai: madeWithAi,
        upload_only: isTikTok ? uploadOnly : false,
        date: mode === 'schedule' ? new Date(date).toISOString() : null,
      }
      const response = await api(`/api/jobs/${job.id}/clips/${clip.id}/postiz`, {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setResult(response)
      setView('done')
      onSent(response)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !busy) onClose()
    }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Trimite în Postiz">
        <div className="modal-head">
          <div className="modal-title">
            <span className="modal-icon"><IconPlug width={18} height={18} /></span>
            <div>
              <span className="eyebrow">Publicare</span>
              <h2>Trimite în Postiz</h2>
            </div>
          </div>
          <button className="modal-close" type="button" onClick={onClose} disabled={busy} aria-label="Închide">
            <IconX width={17} height={17} />
          </button>
        </div>

        {view === 'settings' && (
          <form className="modal-body" onSubmit={saveSettings}>
            {connected ? (
              <div className="postiz-banner ok">
                <IconCheck width={16} height={16} />
                <div>
                  <strong>Postiz este conectat</strong>
                  <span>
                    {status?.organization?.name ? `Workspace: ${status.organization.name}. ` : ''}
                    {integrations.length
                      ? `${integrations.length} canale disponibile.`
                      : 'Adaugă un canal în Postiz înainte de a trimite clipuri.'}
                  </span>
                </div>
              </div>
            ) : (
              <p className="modal-note">
                Conectează ClipRo la Postiz. Folosește Postiz Cloud sau instanța locală pornită cu Docker.
                Cheia o găsești în Postiz → <strong>Settings → Developers → API</strong>.
              </p>
            )}

            <label className="field">
              <span>Adresa Postiz</span>
              <input
                type="text"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="http://127.0.0.1:4007"
                spellCheck={false}
                autoComplete="off"
              />
              <small>Self-hosted: <code>http://127.0.0.1:4007</code> · Cloud: <code>https://api.postiz.com</code></small>
            </label>

            <label className="field">
              <span>Cheie API {status?.api_key_set && <em>salvată · {status.api_key_hint}</em>}</span>
              <input
                type="password"
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
                placeholder={status?.api_key_set ? 'Lasă gol ca să păstrezi cheia actuală' : 'Lipește cheia API Postiz'}
                spellCheck={false}
                autoComplete="off"
              />
              <small>Cheia se salvează doar local, în <code>data/postiz.json</code>.</small>
            </label>

            {error && <p className="modal-error">{error}</p>}

            <div className="modal-actions">
              {status?.api_key_set && (
                <button className="btn small ghost" type="button" onClick={disconnect} disabled={busy}>
                  Deconectează
                </button>
              )}
              <a className="btn small subtle" href={status?.ui_url || url} target="_blank" rel="noreferrer">
                <IconExternal width={14} height={14} /> Deschide Postiz
              </a>
              <button className="btn primary" type="submit" disabled={busy}>
                {busy ? <span className="spinner small" /> : <IconSettings width={15} height={15} />}
                Salvează și verifică
              </button>
              {connected && clip && (
                <button className="btn primary" type="button" onClick={() => setView('compose')} disabled={busy}>
                  Continuă <IconSend width={15} height={15} />
                </button>
              )}
            </div>
          </form>
        )}

        {view === 'compose' && (
          <form className="modal-body" onSubmit={publish}>
            {!connected ? (
              <div className="postiz-banner warn">
                <IconPlug width={16} height={16} />
                <div>
                  <strong>Postiz nu este conectat</strong>
                  <span>Verifică adresa și cheia API.</span>
                </div>
              </div>
            ) : integrations.length === 0 ? (
              <div className="postiz-banner warn">
                <IconPlug width={16} height={16} />
                <div>
                  <strong>Niciun canal conectat</strong>
                  <span>
                    Deschide Postiz, adaugă TikTok sau YouTube, apoi reîmprospătează.
                  </span>
                </div>
              </div>
            ) : (
              <>
                <div className="field-row">
                  <label className="field">
                    <span>Canal</span>
                    <select value={integrationId} onChange={(event) => setIntegrationId(event.target.value)}>
                      {integrations.map((channel) => (
                        <option key={channel.id} value={channel.id} disabled={channel.disabled}>
                          {channel.platform} · {channel.name}{channel.disabled ? ' (oprit)' : ''}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="field">
                    <span>Titlu</span>
                    <input
                      type="text"
                      value={title}
                      onChange={(event) => setTitle(event.target.value)}
                      maxLength={120}
                      placeholder="Titlul clipului"
                    />
                  </label>
                </div>

                <label className="field">
                  <span>Descriere / caption</span>
                  <textarea
                    value={caption}
                    onChange={(event) => setCaption(event.target.value)}
                    rows={5}
                    maxLength={4000}
                    placeholder="Textul postării, cu hashtag-uri"
                  />
                  <small>{caption.length} caractere · hashtag-urile din descriere sunt păstrate.</small>
                </label>

                <div className="field">
                  <span>Cum trimiți</span>
                  <div className="mode-grid">
                    {MODES.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className={`mode-card${mode === item.id ? ' is-active' : ''}`}
                        onClick={() => setMode(item.id)}
                      >
                        <strong>{item.label}</strong>
                        <small>{item.note}</small>
                      </button>
                    ))}
                  </div>
                </div>

                {mode === 'schedule' && (
                  <label className="field">
                    <span>Data și ora</span>
                    <input type="datetime-local" value={date} onChange={(event) => setDate(event.target.value)} />
                    <small>Ora este locală; Postiz primește data în UTC.</small>
                  </label>
                )}

                <div className="field-row">
                  <label className="field">
                    <span>Vizibilitate</span>
                    <select value={privacy} onChange={(event) => setPrivacy(event.target.value)}>
                      {PRIVACY_OPTIONS.map((option) => (
                        <option key={option.id} value={option.id}>{option.label}</option>
                      ))}
                    </select>
                    {isYouTube && <small>YouTube: Public → public, Doar eu → privat, restul → unlisted.</small>}
                  </label>
                  {clip && (
                    <div className="field postiz-clip-info">
                      <span>Clip</span>
                      <strong>{clip.title}</strong>
                      <small>#{clip.index} · {Math.round(Number(clip.duration) || 0)}s · fișier {clip.file}</small>
                    </div>
                  )}
                </div>

                {isTikTok && (
                  <div className="tiktok-options">
                    <span className="setting-label">Setări TikTok</span>
                    <div className="toggle-grid">
                      <label className="toggle"><input type="checkbox" checked={comments} onChange={(event) => setComments(event.target.checked)} /><span>Permite comentarii</span></label>
                      <label className="toggle"><input type="checkbox" checked={duet} onChange={(event) => setDuet(event.target.checked)} /><span>Permite duet</span></label>
                      <label className="toggle"><input type="checkbox" checked={stitch} onChange={(event) => setStitch(event.target.checked)} /><span>Permite stitch</span></label>
                      <label className="toggle"><input type="checkbox" checked={madeWithAi} onChange={(event) => setMadeWithAi(event.target.checked)} /><span>Conținut AI</span></label>
                      <label className="toggle wide"><input type="checkbox" checked={uploadOnly} onChange={(event) => setUploadOnly(event.target.checked)} /><span>Trimite în inbox TikTok, fără publicare automată</span></label>
                    </div>
                    <p className="modal-hint">
                      Până când aplicația TikTok trece de auditul TikTok, postările publice pot fi limitate la privat de către TikTok.
                    </p>
                  </div>
                )}
              </>
            )}

            {error && <p className="modal-error">{error}</p>}

            <div className="modal-actions">
              <button className="btn ghost" type="button" onClick={() => { setView('settings'); setError('') }} disabled={busy}>
                Setări conexiune
              </button>
              <button className="btn primary" type="submit" disabled={busy || !connected || integrations.length === 0}>
                {busy ? <span className="spinner small" /> : <IconSend width={16} height={16} />}
                {busy ? 'Se trimite…' : mode === 'now' ? 'Publică acum' : mode === 'schedule' ? 'Programează' : 'Creează draft'}
              </button>
            </div>
          </form>
        )}

        {view === 'done' && result && (
          <div className="modal-body">
            <div className="postiz-banner ok big">
              <IconCheck width={20} height={20} />
              <div>
                <strong>Trimis în Postiz</strong>
                <span>
                  {result.postiz?.platform} · {result.postiz?.integration_name} ·{' '}
                  {result.postiz?.mode === 'now' ? 'publicare pornită' : result.postiz?.mode === 'schedule' ? 'programat' : 'draft creat'}
                </span>
              </div>
            </div>

            <dl className="result-list">
              <div><dt>Post ID</dt><dd><code>{result.postiz?.post_id || '—'}</code></dd></div>
              <div><dt>Canal</dt><dd>{result.postiz?.integration_name || result.postiz?.integration_id}</dd></div>
              <div><dt>Fișier media</dt><dd><code>{result.media?.id || '—'}</code></dd></div>
            </dl>

            <p className="modal-note">
              {result.postiz?.mode === 'draft'
                ? 'Draftul apare în Postiz, la posts. Îl poți verifica și programa de acolo.'
                : result.postiz?.mode === 'schedule'
                  ? 'Postarea este programată. O vezi în calendarul Postiz.'
                  : 'Publicarea a fost trimisă către platformă. Verifică notificările Postiz pentru rezultat.'}
            </p>

            <div className="modal-actions">
              <a className="btn primary" href={result.postiz_url || status?.ui_url} target="_blank" rel="noreferrer">
                <IconExternal width={15} height={15} /> Deschide Postiz
              </a>
              <button className="btn subtle" type="button" onClick={onClose}>Închide</button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
