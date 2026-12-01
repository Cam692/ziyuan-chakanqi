import { reactive } from 'vue'
import { get } from './api'

export const store = reactive({
  hosts: [],
  groups: [],
  summary: { total: 0, online: 0, offline: 0, avg_cpu: 0, avg_mem: 0, critical: 0, warning: 0, silenced: 0 },
  alerts: [],
  updatedAt: 0,
  error: null,
  mock: false,
  loading: true
})

let timer = null

export async function refreshOverview() {
  try {
    const data = await get('/api/overview')
    store.hosts = data.hosts || []
    store.groups = data.groups || []
    store.summary = data.summary || store.summary
    store.alerts = data.alerts || []
    store.mock = Boolean(data.mock)
    store.updatedAt = data.timestamp || Date.now()
    store.error = null
  } catch (err) {
    store.error = err.message || '无法获取数据'
  } finally {
    store.loading = false
  }
}

export function startPolling(interval = 3000) {
  stopPolling()
  refreshOverview()
  timer = window.setInterval(refreshOverview, interval)
}

export function stopPolling() {
  if (timer) {
    window.clearInterval(timer)
    timer = null
  }
}

export function groupedHosts() {
  const groups = new Map()
  for (const host of store.hosts) {
    const key = host.group || '默认'
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push(host)
  }
  return Array.from(groups.entries()).map(([name, hosts]) => ({ name, hosts }))
}
