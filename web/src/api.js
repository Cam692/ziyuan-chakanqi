const BASE = import.meta.env.VITE_API_BASE || ''

export async function api(path, options = {}) {
  const resp = await fetch(BASE + path, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    ...options
  })
  if (resp.status === 401) {
    if (!path.startsWith('/api/session') && !path.startsWith('/api/login')) {
      window.dispatchEvent(new CustomEvent('cv:unauthorized'))
    }
    throw new Error('登录状态已失效，请重新登录')
  }
  if (!resp.ok) {
    let message = `请求失败 (${resp.status})`
    try {
      const body = await resp.json()
      if (body && body.detail) message = typeof body.detail === 'string' ? body.detail : message
    } catch {
      /* 忽略非 JSON 响应 */
    }
    throw new Error(message)
  }
  return resp.json()
}

export const get = (path) => api(path)
export const post = (path, data) => api(path, { method: 'POST', body: JSON.stringify(data) })
export const put = (path, data) => api(path, { method: 'PUT', body: JSON.stringify(data) })
export const del = (path) => api(path, { method: 'DELETE' })
