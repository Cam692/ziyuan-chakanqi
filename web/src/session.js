import { reactive } from 'vue'
import { get, post } from './api'

export const session = reactive({
  user: null,
  checked: false,
  authDisabled: false
})

const ROLE_LEVEL = { admin: 3, operator: 2, viewer: 1 }

export async function loadSession() {
  try {
    const data = await get('/api/session')
    session.user = data.user || null
    session.authDisabled = Boolean(data.auth_disabled)
  } catch {
    session.user = null
  } finally {
    session.checked = true
  }
  return session.user
}

export async function login(username, password) {
  const data = await post('/api/login', { username, password })
  session.user = data.user
  session.checked = true
  return data.user
}

export async function logout() {
  try {
    await post('/api/logout', {})
  } catch {
    /* 退出失败也清理本地状态 */
  }
  session.user = null
}

export function can(role) {
  if (!session.user) return false
  return (ROLE_LEVEL[session.user.role] || 0) >= (ROLE_LEVEL[role] || 99)
}
