import { useState } from 'react'
import { fmtDuration } from '../api.js'
import { IconBrush, IconCopy, IconDownload, IconSend, IconSpark, IconZip } from './Icons.jsx'

function copyText(text) {
  if (navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text)
  }
  const area = document.createElement('textarea')
  area.value = text
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  document.execCommand('copy')
  document.body.removeChild(area)
  return Promise.resolve()
}

function ClipCard({ job, clip, onPostiz, onStyle, onCover }) {
  const [copied, setCopied] = useState(false)
  const [coverBusy, setCoverBusy] = useState(false)
  const score = Math.round((Number(clip.score) || 0) * 100) / 10
  const mediaUrl = `/api/jobs/${job.id}/media/${clip.file}`
  const thumbUrl = `/api/jobs/${job.id}/media/${clip.thumb}`
  const coverUrl = clip.cover ? `/api/jobs/${job.id}/media/${clip.cover}` : ''
  const downloadUrl = `/api/jobs/${job.id}/clips/${clip.id}`

  const onCopy = async () => {
    try {
      await copyText(clip.caption || clip.description || clip.title)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  return (
    <article className="clip-card">
      <div className="clip-video">
        <video
          src={mediaUrl}
          poster={coverUrl || thumbUrl}
          controls
          playsInline
          preload="metadata"
          aria-label={`Clip: ${clip.title}`}
        />
        <span className="clip-rank">#{clip.index}</span>
        {score > 0 && <span className="clip-score"><IconSpark width={13} height={13} /> {score.toFixed(1)}</span>}
        {clip.postiz && (
          <span className="clip-sent" title={`Trimis în Postiz · ${clip.postiz.mode || ''}`}>
            <IconSend width={12} height={12} /> Postiz
          </span>
        )}
      </div>
      <div className="clip-body">
        <h3>{clip.title}</h3>
        <p className="clip-hook">{clip.hook && clip.hook !== clip.title ? clip.hook : clip.description}</p>
        <div className="clip-meta">
          <span>{fmtDuration(clip.duration)}</span>
          <span className="dot" />
          <span>începe la {fmtDuration(clip.start)}</span>
        </div>
        {clip.tags?.length > 0 && (
          <div className="clip-tags">
            {clip.tags.slice(0, 5).map((tag) => <span key={tag}>#{tag}</span>)}
          </div>
        )}
        <div className="clip-actions">
          <a className="btn small primary" href={downloadUrl} download>
            <IconDownload width={15} height={15} /> Descarcă
          </a>
          <button
            className="btn small subtle"
            type="button"
            disabled={coverBusy || job.status !== 'done'}
            onClick={async () => { setCoverBusy(true); try { await onCover(clip) } finally { setCoverBusy(false) } }}
            title="Alege local cadrul și textul copertei cu AI"
          >
            <IconSpark width={15} height={15} /> {coverBusy ? 'Creez coperta…' : clip.cover ? 'Refă coperta AI' : 'Creează coperta AI'}
          </button>
          {coverUrl && <a className="btn small subtle" href={coverUrl} download={`coperta-${clip.id}.jpg`}><IconDownload width={15} height={15} /> Copertă</a>}
          <button className="btn small subtle" onClick={onCopy}>
            <IconCopy width={15} height={15} /> {copied ? 'Copiat!' : 'Copiază descrierea'}
          </button>
          <button
            className="btn small style-btn"
            type="button"
            onClick={() => onStyle(clip)}
            disabled={job.status !== 'done'}
            title={job.status !== 'done' ? 'Așteaptă să se termine procesarea' : 'Schimbă stilul acestui clip'}
          >
            <IconBrush width={15} height={15} /> Editează stilul
          </button>
        </div>
        {clip.postiz && (
          <p className="clip-postiz-note">
            Trimis în Postiz{clip.postiz.integration_name ? ` · ${clip.postiz.integration_name}` : ''}
            {clip.postiz.mode === 'draft' ? ' · draft' : clip.postiz.mode === 'schedule' ? ' · programat' : ' · publicat'}
          </p>
        )}
      </div>
    </article>
  )
}

export default function ClipGrid({ job, onPostiz, onStyle, onCover }) {
  const clips = job.clips || []
  const active = job.status === 'running' || job.status === 'queued'
  const pending = Math.max(0, (job.clip_total || 0) - clips.length)
  if (!clips.length && !active) return null

  return (
    <section className="results">
      <div className="results-head">
        <div>
          <span className="eyebrow">Rezultate</span>
          <h2>{clips.length} {clips.length === 1 ? 'clip gata' : 'clipuri gata'}{pending ? ` · ${pending} în lucru` : ''}</h2>
        </div>
        {clips.length > 0 && (
          <div className="results-actions">
            <a className="btn subtle" href={`/api/jobs/${job.id}/captions`}>
              <IconCopy width={15} height={15} /> Descrieri
            </a>
            <a className="btn primary" href={`/api/jobs/${job.id}/zip`}>
              <IconZip width={15} height={15} /> Descarcă tot
            </a>
          </div>
        )}
      </div>

      <div className="clip-grid">
        {clips.map((clip) => <ClipCard key={clip.id} job={job} clip={clip} onPostiz={onPostiz} onStyle={onStyle} onCover={onCover} />)}
        {pending > 0 && Array.from({ length: Math.min(pending, 4) }).map((_, index) => (
          <div className="clip-card skeleton" key={`skeleton-${index}`}>
            <div className="clip-video skeleton-video">
              <span className="spinner" />
            </div>
            <div className="clip-body">
              <span className="skeleton-line wide" />
              <span className="skeleton-line" />
              <span className="skeleton-line short" />
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
