import { useCallback, useEffect, useRef, useState } from 'react'
import { ACTIVE_STATUSES, api } from './api.js'
import ClipGrid from './components/ClipGrid.jsx'
import HistoryList from './components/HistoryList.jsx'
import JobProgress from './components/JobProgress.jsx'
import PostizDialog from './components/PostizDialog.jsx'
import PostizPanel from './components/PostizPanel.jsx'
import StylePicker from './components/StylePicker.jsx'
import {
  IconArrow, IconBolt, IconBrush, IconCap, IconLink, IconScissors, IconSpark, IconX,
} from './components/Icons.jsx'

const LAST_JOB_KEY = 'clipro:lastJob'
const COUNT_OPTIONS = [3, 5, 8, 10]
const QUALITY_OPTIONS = [
  { id: 'rapid', label: 'Rapid', note: '720p · cel mai repede' },
  { id: 'hd', label: 'HD', note: '1080p · calitate maximă' },
]
const FRAMING_OPTIONS = [
  { id: 'smart', label: 'Smart crop', note: 'Urmărește fața și centrează subiectul' },
  { id: 'blur', label: 'Fundal blurat', note: 'Video întreg, fundal estompat' },
]
const CAPTION_OPTIONS = [
  { id: 'auto', label: 'Automat', note: 'Subtitrare din sursă, apoi Whisper' },
  { id: 'source', label: 'Din sursa video', note: 'Ia pista disponibilă' },
  { id: 'whisper', label: 'Whisper local', note: 'Transcrie direct audio-ul' },
]

function sourcePlatform(value) {
  try {
    const raw = value.trim()
    const parsed = new URL(/^https?:\/\//i.test(raw) ? raw : `https://${raw}`)
    const host = parsed.hostname.toLowerCase().replace(/\.$/, '')
    const portOk = !parsed.port || parsed.port === '80' || parsed.port === '443'
    if (!portOk || parsed.username || parsed.password) return ''
    if (['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be', 'www.youtu.be'].includes(host)) return 'YouTube'
    if (['instagram.com', 'www.instagram.com', 'm.instagram.com'].includes(host)) return 'Instagram'
    if (['facebook.com', 'www.facebook.com', 'm.facebook.com', 'web.facebook.com', 'fb.watch', 'www.fb.watch'].includes(host)) return 'Facebook'
  } catch {
    return ''
  }
  return ''
}

export default function App() {
  const [styles, setStyles] = useState([])
  const [system, setSystem] = useState(null)
  const [history, setHistory] = useState([])
  const [url, setUrl] = useState('')
  const [videoFile, setVideoFile] = useState(null)
  const [style, setStyle] = useState('viral')
  const [count, setCount] = useState(5)
  const [framing, setFraming] = useState('smart')
  const [quality, setQuality] = useState('hd')
  const [captions, setCaptions] = useState('auto')
  const [syncSubtitles, setSyncSubtitles] = useState(true)
  const [job, setJob] = useState(null)
  const [activeId, setActiveId] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [postiz, setPostiz] = useState(null)
  const [postizLoading, setPostizLoading] = useState(true)
  const [postizDialog, setPostizDialog] = useState(null)
  const [postizStyle, setPostizStyle] = useState('')
  const [rerenderDialog, setRerenderDialog] = useState(null)
  const [rerenderClipId, setRerenderClipId] = useState(null)
  const progressRef = useRef(null)

  const refreshPostiz = useCallback(async () => {
    setPostizLoading(true)
    try {
      const data = await api('/api/postiz/status')
      setPostiz(data)
    } catch (requestError) {
      setPostiz({
        configured: false,
        reachable: false,
        connected: false,
        integrations: [],
        error: requestError.message,
      })
    } finally {
      setPostizLoading(false)
    }
  }, [])

  const refreshHistory = useCallback(async () => {
    try {
      const data = await api('/api/jobs?limit=30')
      setHistory(Array.isArray(data) ? data : [])
    } catch {
      /* history is non-critical */
    }
  }, [])

  useEffect(() => {
    let alive = true
    ;(async () => {
      const [styleResult, systemResult] = await Promise.allSettled([
        api('/api/styles'),
        api('/api/system'),
      ])
      if (!alive) return
      if (styleResult.status === 'fulfilled') setStyles(styleResult.value || [])
      if (systemResult.status === 'fulfilled') setSystem(systemResult.value)
      await refreshHistory()
      const saved = localStorage.getItem(LAST_JOB_KEY)
      if (saved && alive) {
        try {
          const restored = await api(`/api/jobs/${saved}`)
          if (alive && restored) {
            setJob(restored)
            setActiveId(saved)
          }
        } catch {
          localStorage.removeItem(LAST_JOB_KEY)
        }
      }
    })()
    return () => { alive = false }
  }, [refreshHistory])

  useEffect(() => {
    refreshPostiz()
  }, [refreshPostiz])

  useEffect(() => {
    if (!activeId) return undefined
    let stopped = false
    let timer = null
    const tick = async () => {
      try {
        const data = await api(`/api/jobs/${activeId}`)
        if (stopped) return
        setJob(data)
        if (!ACTIVE_STATUSES.has(data.status)) {
          refreshHistory()
          return
        }
      } catch (requestError) {
        if (!stopped) setError(requestError.message)
        return
      }
      if (!stopped) timer = setTimeout(tick, 1300)
    }
    tick()
    return () => {
      stopped = true
      if (timer) clearTimeout(timer)
    }
  }, [activeId, refreshHistory])

  const running = job && ACTIVE_STATUSES.has(job.status)

  const scrollToProgress = () => {
    setTimeout(() => progressRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 120)
  }

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    setNotice('')
    if (running) {
      scrollToProgress()
      setNotice('Un job este deja în lucru. Așteaptă să se termine sau anulează-l.')
      return
    }
    if (!videoFile && !sourcePlatform(url)) {
      setError('Pune un link video YouTube, Instagram sau Facebook public, ori alege un fișier video.')
      return
    }
    setSubmitting(true)
    try {
      let created
      if (videoFile) {
        const formData = new FormData()
        formData.append('file', videoFile)
        formData.append('style', style)
        formData.append('clip_count', String(count))
        formData.append('framing', framing)
        formData.append('quality', quality)
        created = await api('/api/jobs/upload', { method: 'POST', body: formData })
      } else {
        const sourceUrl = /^https?:\/\//i.test(url.trim()) ? url.trim() : `https://${url.trim()}`
        created = await api('/api/jobs', {
          method: 'POST',
          body: JSON.stringify({
            url: sourceUrl,
            style,
            clip_count: count,
            framing,
            quality,
            captions,
            sync_subtitles: syncSubtitles,
          }),
        })
      }
      setJob(created)
      setActiveId(created.id)
      localStorage.setItem(LAST_JOB_KEY, created.id)
      refreshHistory()
      scrollToProgress()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSubmitting(false)
    }
  }

  const startNew = () => {
    setJob(null)
    setActiveId(null)
    localStorage.removeItem(LAST_JOB_KEY)
    setError('')
    setNotice('')
    setUrl('')
    setVideoFile(null)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const cancel = async () => {
    if (!job) return
    try {
      await api(`/api/jobs/${job.id}/cancel`, { method: 'POST' })
      setNotice('Anularea a fost trimisă…')
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const selectHistory = async (item) => {
    try {
      const data = await api(`/api/jobs/${item.id}`)
      setJob(data)
      setActiveId(item.id)
      localStorage.setItem(LAST_JOB_KEY, item.id)
      scrollToProgress()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const deleteHistory = async (item) => {
    if (!window.confirm(`Ștergi jobul „${item.title || 'Video YouTube'}” și fișierele lui?`)) return
    try {
      await api(`/api/jobs/${item.id}`, { method: 'DELETE' })
      if (job?.id === item.id) startNew()
      refreshHistory()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const paste = async () => {
    try {
      const text = await navigator.clipboard.readText()
      if (text) { setUrl(text.trim()); setVideoFile(null); setCaptions('auto') }
    } catch {
      setNotice('Nu pot citi clipboard-ul. Lipește manual linkul.')
    }
  }

  const generateCover = async (clip) => {
    if (!job || !clip) return
    setError('')
    setNotice('')
    try {
      const result = await api(`/api/jobs/${job.id}/clips/${clip.id}/cover`, { method: 'POST' })
      setJob((current) => current ? ({
        ...current,
        clips: (current.clips || []).map((item) => (
          String(item.id) === String(result.clip.id) ? result.clip : item
        )),
      }) : current)
      setNotice(`Coperta AI pentru „${clip.title || 'clip'}” este gata.`)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  const openPostiz = (clip) => {
    setPostizDialog({ clip, setupOnly: false })
  }

  const openPostizSetup = () => {
    setPostizDialog({ clip: job?.clips?.[0] || null, setupOnly: true })
  }

  const openStylePicker = (clip) => {
    setError('')
    setNotice('')
    setRerenderDialog({
      clip,
      style: clip.style || job?.style || style || 'viral',
      subtitleOffset: Number(clip.subtitle_offset) || 0,
      hook: clip.hook || clip.title || '',
      hookMode: clip.hook_mode || 'bold',
    })
  }

  const applyStyle = async () => {
    if (!job || !rerenderDialog || rerenderClipId) return
    const clip = rerenderDialog.clip
    setRerenderClipId(String(clip.id))
    setError('')
    setNotice('')
    try {
      const result = await api('/api/jobs/' + job.id + '/clips/' + clip.id + '/rerender', {
        method: 'POST',
        body: JSON.stringify({
          style: rerenderDialog.style,
          framing: clip.framing || job.framing || 'smart',
          quality: clip.quality || job.quality || 'hd',
          subtitle_offset: Number(rerenderDialog.subtitleOffset) || 0,
          hook: rerenderDialog.hook,
          hook_mode: rerenderDialog.hookMode,
        }),
      })
      setJob((current) => current ? ({
        ...current,
        clips: (current.clips || []).map((item) => (
          String(item.id) === String(result.clip.id) ? result.clip : item
        )),
      }) : current)
      setNotice(result.message || ('Stilul a fost aplicat clipului „' + clip.title + '”.'))
      setRerenderDialog(null)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setRerenderClipId(null)
    }
  }

  const handlePostizSent = (result) => {
    if (!result?.clip) return
    setJob((current) => {
      if (!current) return current
      return {
        ...current,
        clips: (current.clips || []).map((item) => (
          String(item.id) === String(result.clip.id) ? result.clip : item
        )),
      }
    })
  }

  const encoder = system?.encoder === 'QSV' ? 'Intel QSV' : 'x264 CPU'
  const llmLocal = (system?.ollama || []).length > 0
  const isCodespaces = window.location.hostname.endsWith('.app.github.dev')

  return (
    <div className="app">
      <div className="aurora aurora-a" />
      <div className="aurora aurora-b" />

      <header className="topbar">
        <a className="brand" href="/" onClick={(event) => { event.preventDefault(); startNew() }}>
          <span className="brand-mark"><IconScissors width={18} height={18} /></span>
          <span>Clip<span>Ro</span></span>
        </a>
        <div className="topbar-right">
          <span className="pill"><span className="dot-live" /> {isCodespaces ? 'Cloud privat' : 'Studio local'}</span>
          {postiz?.configured && (
            <span className="pill hide-sm"><span className={`dot-live${postiz.connected ? '' : ' dim'}`} /> Postiz</span>
          )}
          <span className="pill hide-sm"><IconBolt width={13} height={13} /> {encoder}</span>
          <span className="pill hide-sm"><span className={`dot-live${llmLocal ? '' : ' dim'}`} /> {llmLocal ? 'LLM local' : 'LLM cloud'}</span>
        </div>
      </header>

      <main className="shell">
        <section className="hero">
          <span className="eyebrow"><IconSpark width={14} height={14} /> AutoClip moment finder · subtitrări în română</span>
          <h1>Transformă un video lung în <span>clipuri care opresc scroll-ul.</span></h1>
          <p>
            Lipești un link YouTube, Instagram sau Facebook, alegi stilul, iar ClipRo găsește momentele tari,
            le taie vertical și le pune subtitrări karaoke în română.
          </p>
          <div className="hero-stats">
            <span><strong>1080×1920</strong> vertical</span>
            <span><strong>25–90s</strong> per clip</span>
            <span><strong>0 lei</strong> · {isCodespaces ? 'rulează în Codespaces' : 'rulează local'}</span>
          </div>
        </section>

        <div className="layout">
          <div className="main-col">
            <form className="studio-card" onSubmit={submit}>
              <div className="form-block">
                <div className="block-head">
                  <span className="step-no">01</span>
                  <div>
                    <h2>Link video</h2>
                    <p>YouTube, Instagram Reel sau postare video publică de pe Facebook.</p>
                  </div>
                </div>
                <div className={`url-field${error ? ' has-error' : ''}`}>
                  <IconLink width={18} height={18} />
                  <input
                    type="text"
                    inputMode="url"
                    placeholder="YouTube, instagram.com/reel/... sau facebook.com/reel/..."
                    value={url}
                    onChange={(event) => { setUrl(event.target.value); setVideoFile(null); setCaptions('auto'); setError('') }}
                    aria-label="Link YouTube, Instagram sau Facebook"
                  />
                  <button type="button" className="paste-btn" onClick={paste}>Lipește</button>
                </div>
                <div className="upload-option">
                  <label htmlFor="source-video">Sau alege un fișier video din telefon (MP4, MOV, MKV, WebM · max. 1 GB)</label>
                  <input
                    id="source-video"
                    type="file"
                    accept="video/mp4,video/quicktime,video/x-matroska,video/webm,.m4v"
                    onChange={(event) => { setVideoFile(event.target.files?.[0] || null); setUrl(''); setCaptions(event.target.files?.[0] ? 'whisper' : 'auto'); setError('') }}
                  />
                  {videoFile && <small className="selected-file">Selectat: {videoFile.name} · {(videoFile.size / 1024 / 1024).toFixed(0)} MB</small>}
                  <small>Linkurile private ori blocate de platformă pot necesita autentificare; poți încărca și fișierul video din telefon. Încărcarea folosește Whisper pentru subtitrări.</small>
                </div>
                {error && <p className="form-error">{error}</p>}
              </div>

              <div className="form-block">
                <div className="block-head">
                  <span className="step-no">02</span>
                  <div>
                    <h2>Alege stilul</h2>
                    <p>Fiecare stil schimbă grade-ul video și felul în care apar subtitrările.</p>
                  </div>
                </div>
                <StylePicker styles={styles} value={style} onChange={setStyle} />
              </div>

              <div className="form-block">
                <div className="block-head">
                  <span className="step-no">03</span>
                  <div>
                    <h2>Setări rapide</h2>
                    <p>Implicit e echilibrul bun pentru TikTok.</p>
                  </div>
                </div>

                <div className="settings-row">
                  <div className="setting">
                    <span className="setting-label">Număr de clipuri</span>
                    <div className="segmented">
                      {COUNT_OPTIONS.map((value) => (
                        <button
                          type="button"
                          key={value}
                          className={count === value ? 'is-active' : ''}
                          onClick={() => setCount(value)}
                        >
                          {value}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="setting">
                    <span className="setting-label">Încadrare</span>
                    <div className="option-pair">
                      {FRAMING_OPTIONS.map((option) => (
                        <button
                          type="button"
                          key={option.id}
                          className={`option${framing === option.id ? ' is-active' : ''}`}
                          onClick={() => setFraming(option.id)}
                        >
                          <strong>{option.label}</strong>
                          <small>{option.note}</small>
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="setting">
                    <span className="setting-label">Calitate</span>
                    <div className="option-pair">
                      {QUALITY_OPTIONS.map((option) => (
                        <button
                          type="button"
                          key={option.id}
                          className={`option${quality === option.id ? ' is-active' : ''}`}
                          onClick={() => setQuality(option.id)}
                        >
                          <strong>{option.label}</strong>
                          <small>{option.note}</small>
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="setting">
                    <span className="setting-label">Subtitrări</span>
                    <div className="option-triple">
                      {CAPTION_OPTIONS.map((option) => (
                        <button
                          type="button"
                          key={option.id}
                          className={`option${captions === option.id ? ' is-active' : ''}`}
                          onClick={() => setCaptions(option.id)}
                        >
                          <strong>{option.label}</strong>
                          <small>{option.note}</small>
                        </button>
                      ))}
                    </div>
                    <label className="sync-option">
                      <input type="checkbox" checked={syncSubtitles} disabled={captions === 'whisper'} onChange={(event) => setSyncSubtitles(event.target.checked)} />
                      <span><strong>Sincronizare automată cu audio</strong><small>{videoFile ? 'Whisper transcrie direct audio-ul fișierului încărcat.' : 'Potrivește pista de subtitrare a sursei cu vocea din clipuri; prima utilizare descarcă modelul Whisper (~500 MB).'}</small></span>
                    </label>
                  </div>
                </div>
              </div>

              <div className="submit-row">
                <button className={`btn primary big${submitting ? ' is-loading' : ''}`} type="submit" disabled={submitting}>
                  {submitting ? <span className="spinner small" /> : <IconScissors width={18} height={18} />}
                  {running ? 'Un clip este în lucru…' : videoFile ? 'Încarcă și creează clipurile' : 'Creează clipurile'}
                  {!submitting && !running && <IconArrow width={18} height={18} />}
                </button>
                <p className="submit-note">
                  {videoFile
                    ? 'Fișierul se încarcă în spațiul privat Codespaces; Whisper îl transcrie automat. Șterge jobul după ce descarci clipurile.'
                    : captions === 'source'
                    ? 'Folosește pista de subtitrare oferită de sursa video, când yt-dlp o poate citi. Dacă lipsește, jobul se oprește cu un mesaj clar.'
                    : captions === 'whisper'
                      ? 'Ignoră subtitrarea de pe platformă și transcrie audio local cu Whisper. Util când vrei timpi mai exacți.'
                      : 'Încearcă întâi subtitrarea disponibilă de pe platformă, apoi Whisper local.'}
                </p>
              </div>
            </form>

            {notice && <div className="notice">{notice}</div>}

            <div ref={progressRef} className="progress-anchor">
              {job && (
                <JobProgress
                  job={job}
                  onCancel={cancel}
                  onNew={startNew}
                />
              )}
            </div>

            {job && <ClipGrid job={job} onPostiz={openPostiz} onStyle={openStylePicker} onCover={generateCover} />}

            {!job && (
              <section className="empty-state">
                <div className="phone-mock">
                  <div className="phone-screen">
                    <span className="phone-tag">POV</span>
                    <span className="phone-caption">CLIPUL CARE<br /><em>OPREȘTE</em><br />SCROLL-UL</span>
                    <span className="phone-bar"><i /></span>
                  </div>
                  <div className="phone-glow" />
                </div>
                <div className="empty-copy">
                  <h2>Primele tale clipuri sunt la un link distanță</h2>
                  <p>
                    ClipRo combină selectorul de momente din AutoClip cu FFmpeg și Whisper.
                    {isCodespaces ? ' Rulează într-un spațiu privat în cloud.' : ' Rulează pe calculatorul tău.'}
                    {' '}Fără watermark.
                  </p>
                  <ul>
                    <li><IconSpark width={15} height={15} /> Alege începutul și finalul fiecărui moment, nu taie la întâmplare.</li>
                    <li><IconCap width={15} height={15} /> Subtitrări karaoke, cuvânt cu cuvânt, în română.</li>
                    <li><IconScissors width={15} height={15} /> Crop vertical inteligent după față sau fundal blurat.</li>
                  </ul>
                </div>
              </section>
            )}
          </div>

          <aside className="side-col">
            <HistoryList
              jobs={history}
              activeId={job?.id}
              onSelect={selectHistory}
              onDelete={deleteHistory}
            />

            <PostizPanel
              status={postiz}
              loading={postizLoading}
              onRefresh={refreshPostiz}
              onSetup={openPostizSetup}
            />

            <section className="side-card">
              <h3>Cum funcționează</h3>
              <ol className="how-list">
                <li><span>1</span> Descarcă video-ul și refolosește subtitrările sursei dacă există.</li>
                <li><span>2</span> AutoClip citește transcriptul și alege momentele cu hook.</li>
                <li><span>3</span> Taie 9:16, arde subtitrările și îți dă MP4-ul gata de postat.</li>
              </ol>
            </section>

            <section className="side-card system-card">
              <h3>{isCodespaces ? 'Studio cloud privat' : 'Studio local'}</h3>
              <dl>
                <div><dt>Encoder</dt><dd>{encoder}</dd></div>
                <div><dt>Whisper</dt><dd>{system?.whisper || 'small'} · CPU</dd></div>
                <div><dt>Model local</dt><dd>{llmLocal ? (system.ollama[0] || 'Ollama') : 'Pollinations'}</dd></div>
                <div><dt>Port</dt><dd>{system?.port || 7777}</dd></div>
              </dl>
              <p className="side-note">{isCodespaces ? 'Video-ul încărcat și randările rămân în spațiul privat Codespaces până ștergi jobul.' : 'Totul rulează pe calculatorul tău. Videoclipurile și clipurile rămân pe disc.'}</p>
            </section>
          </aside>
        </div>
      </main>

      <footer className="footer">
        <span>ClipRo · {isCodespaces ? 'studio cloud privat' : 'studio local de clipuri'}</span>
        <span>AutoClip (MIT) + FFmpeg + Whisper + Postiz · fără cont, fără watermark</span>
      </footer>

      {rerenderDialog && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget && !rerenderClipId) setRerenderDialog(null)
        }}>
          <div className="modal style-modal" role="dialog" aria-modal="true" aria-labelledby="style-modal-title">
            <div className="modal-head">
              <div className="modal-title">
                <span className="modal-icon"><IconBrush width={18} height={18} /></span>
                <div>
                  <span className="eyebrow">Aspectul clipului</span>
                  <h2 id="style-modal-title">Editează stilul</h2>
                </div>
              </div>
              <button className="modal-close" type="button" onClick={() => setRerenderDialog(null)} disabled={Boolean(rerenderClipId)} aria-label="Închide">
                <IconX width={17} height={17} />
              </button>
            </div>
            <form className="modal-body" onSubmit={(event) => { event.preventDefault(); applyStyle() }}>
              <p className="modal-note">
                Alege un aspect nou pentru „{rerenderDialog.clip.title || 'clipul selectat'}”.
                ClipRo va re-randa doar acest clip; linkul original și subtitrările rămân salvate.
              </p>
              <label className="field hook-edit">
                <span>Textul hook-ului · primele 3 secunde</span>
                <textarea
                  rows={2}
                  maxLength={60}
                  value={rerenderDialog.hook}
                  onChange={(event) => setRerenderDialog((current) => current ? { ...current, hook: event.target.value } : current)}
                  placeholder="Ex.: Aici s-a schimbat tot"
                />
                <small>Scurt, concret și adevărat față de ce se spune în clip. Evită promisiunile pe care clipul nu le livrează.</small>
              </label>
              <label className="field hook-mode-field">
                <span>Impactul textului</span>
                <select
                  value={rerenderDialog.hookMode}
                  onChange={(event) => setRerenderDialog((current) => current ? { ...current, hookMode: event.target.value } : current)}
                >
                  <option value="bold">Mare și contrastant · recomandat</option>
                  <option value="classic">Discret · în stilul ales</option>
                  <option value="off">Fără text de hook</option>
                </select>
                <small>Varianta mare animă hook-ul în partea de sus, fără să acopere subtitrarea.</small>
              </label>
              <label className="sync-option offset-control">
                <span><strong>Sincronizare subtitrări</strong><small>Valoarea pozitivă întârzie subtitrarea; cea negativă o afișează mai devreme.</small></span>
                <input type="range" min="-5" max="5" step="0.1" value={rerenderDialog.subtitleOffset} onChange={(event) => setRerenderDialog((current) => current ? { ...current, subtitleOffset: Number(event.target.value) } : current)} />
                <output>{Number(rerenderDialog.subtitleOffset).toFixed(1)} s</output>
              </label>
              <StylePicker
                styles={styles}
                value={rerenderDialog.style}
                onChange={(nextStyle) => setRerenderDialog((current) => current ? { ...current, style: nextStyle } : current)}
              />
              <div className="modal-actions">
                <button className="btn subtle" type="button" onClick={() => setRerenderDialog(null)} disabled={Boolean(rerenderClipId)}>
                  Anulează
                </button>
                <button className={rerenderClipId ? 'btn primary is-loading' : 'btn primary'} type="submit" disabled={Boolean(rerenderClipId) || !styles.length}>
                  {rerenderClipId ? <span className="spinner small" /> : <IconBrush width={16} height={16} />}
                  {rerenderClipId ? 'Re-randez clipul…' : 'Aplică și re-randează'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <PostizDialog
        open={Boolean(postizDialog)}
        clip={postizDialog?.clip || null}
        job={job}
        status={postiz}
        setupOnly={Boolean(postizDialog?.setupOnly)}
        onClose={() => setPostizDialog(null)}
        onSaved={setPostiz}
        onSent={handlePostizSent}
      />
    </div>
  )
}
