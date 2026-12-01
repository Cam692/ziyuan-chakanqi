export function fmtPercent(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${Number(value).toFixed(digits)}%`
}

export function fmtRate(bytesPerSec) {
  if (bytesPerSec === null || bytesPerSec === undefined) return '—'
  const v = Number(bytesPerSec)
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)} GB/s`
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)} MB/s`
  if (v >= 1e3) return `${(v / 1e3).toFixed(0)} KB/s`
  return `${v.toFixed(0)} B/s`
}

export function fmtBytes(bytes) {
  if (bytes === null || bytes === undefined) return '—'
  const v = Number(bytes)
  if (v >= 1024 ** 4) return `${(v / 1024 ** 4).toFixed(1)} TB`
  if (v >= 1024 ** 3) return `${(v / 1024 ** 3).toFixed(0)} GB`
  if (v >= 1024 ** 2) return `${(v / 1024 ** 2).toFixed(0)} MB`
  return `${v} B`
}

export function fmtUptime(seconds) {
  if (seconds === null || seconds === undefined) return '—'
  const total = Math.max(0, Math.floor(Number(seconds)))
  const days = Math.floor(total / 86400)
  const hours = Math.floor((total % 86400) / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  if (days > 0) return `${days} 天 ${hours} 小时`
  if (hours > 0) return `${hours} 小时 ${minutes} 分`
  return `${minutes} 分钟`
}

export function fmtLatency(ms) {
  if (ms === null || ms === undefined) return '—'
  return ms < 10 ? `${Number(ms).toFixed(1)} ms` : `${Math.round(ms)} ms`
}

export function fmtTime(ts) {
  if (!ts) return '—'
  const d = new Date(ts)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

export function timeAgo(ts) {
  if (!ts) return '—'
  const diff = Math.max(0, Date.now() - Number(ts))
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  return `${Math.floor(hours / 24)} 天前`
}

export function fmtDateTime(ts) {
  if (!ts) return '—'
  const d = new Date(ts)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** 根据使用率返回状态级别，供圆环与指标着色 */
export function level(value) {
  if (value === null || value === undefined) return 'muted'
  if (value >= 90) return 'danger'
  if (value >= 75) return 'warn'
  return 'ok'
}

export function levelColor(value) {
  const lv = level(value)
  if (lv === 'danger') return 'var(--danger)'
  if (lv === 'warn') return 'var(--warn)'
  if (lv === 'muted') return 'var(--text-3)'
  return 'var(--ok)'
}

export function durationSince(ts) {
  if (!ts) return '—'
  return fmtDuration(Math.max(0, Date.now() - Number(ts)))
}

export function fmtDuration(ms) {
  const total = Math.floor(Math.max(0, Number(ms) || 0) / 1000)
  const minutes = Math.floor(total / 60)
  if (minutes < 60) return `${minutes} 分钟`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时 ${minutes % 60} 分`
  return `${Math.floor(hours / 24)} 天 ${hours % 24} 小时`
}
