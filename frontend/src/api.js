export async function api(path, options = {}) {
  const headers = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers || {}),
  }
  const response = await fetch(path, { ...options, headers })
  const raw = await response.text()
  let data = null
  try {
    data = raw ? JSON.parse(raw) : null
  } catch {
    data = raw
  }
  if (!response.ok) {
    const detail = data && typeof data === 'object' ? data.detail || data.message : data
    throw new Error(typeof detail === 'string' ? detail : `Eroare ${response.status}`)
  }
  return data
}

export function fmtDuration(seconds) {
  const value = Math.max(0, Math.round(Number(seconds) || 0))
  return `${Math.floor(value / 60)}:${String(value % 60).padStart(2, '0')}`
}

export function timeAgo(unixSeconds) {
  const value = Number(unixSeconds) || 0
  const diff = Math.max(0, Date.now() / 1000 - value)
  if (diff < 60) return 'acum câteva secunde'
  if (diff < 3600) return `acum ${Math.floor(diff / 60)} min`
  if (diff < 86400) return `acum ${Math.floor(diff / 3600)} h`
  return new Date(value * 1000).toLocaleDateString('ro-RO', { day: 'numeric', month: 'short' })
}

export function formatEta(job) {
  if (!job || job.status !== 'done' || !job.elapsed) return ''
  return fmtDuration(job.elapsed)
}

export const ACTIVE_STATUSES = new Set(['queued', 'running'])
