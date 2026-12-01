<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { store } from '../store'
import { session, logout } from '../session'
import { fmtTime } from '../utils/format'

const route = useRoute()
const router = useRouter()

const links = computed(() => {
  const items = [
    { to: '/', label: '总览', match: 'overview' },
    { to: '/connectivity', label: '网络连通性', match: 'connectivity' },
    { to: '/services', label: '服务可用性', match: 'services' },
    { to: '/alerts', label: '告警', match: 'alerts' },
    { to: '/report', label: '报表', match: 'report' },
    { to: '/hosts', label: '主机管理', match: 'hosts' }
  ]
  if (session.user?.role === 'admin') {
    items.push({ to: '/settings', label: '设置', match: 'settings' })
  }
  return items
})

const alertCount = computed(() => store.summary.critical + store.summary.warning)
const isActive = (link) => route.name === link.match

async function onLogout() {
  await logout()
  router.replace('/login')
}
</script>

<template>
  <header class="nav">
    <div class="nav-inner">
      <RouterLink to="/" class="brand">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <rect x="2.5" y="3.5" width="19" height="13" rx="2" />
          <path d="M8.5 20.5h7M12 16.5v4" />
        </svg>
        <span>系统资源查看器</span>
      </RouterLink>

      <nav class="links">
        <RouterLink v-for="link in links" :key="link.to" :to="link.to" class="link" :class="{ active: isActive(link) }">
          {{ link.label }}
          <span v-if="link.match === 'alerts' && alertCount" class="badge">{{ alertCount }}</span>
        </RouterLink>
      </nav>

      <div class="status">
        <span v-if="store.mock" class="tag">演示数据</span>
        <span class="live" :class="{ error: store.error }">
          <i class="dot" />
          {{ store.error ? '连接异常' : '实时' }}
        </span>
        <span class="updated mono">{{ store.updatedAt ? fmtTime(store.updatedAt) : '—' }}</span>
        <div v-if="session.user" class="user">
          <span class="uname">{{ session.user.username }}</span>
          <span class="tag">{{ session.user.role_label }}</span>
          <button class="btn btn-sm logout" type="button" @click="onLogout">退出</button>
        </div>
      </div>
    </div>
  </header>
</template>

<style scoped>
.nav {
  position: fixed;
  inset: 0 0 auto 0;
  z-index: 100;
  height: var(--nav-h);
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: saturate(180%) blur(20px);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  border-bottom: 1px solid rgba(0, 0, 0, 0.06);
}

.nav-inner {
  max-width: var(--page-max);
  height: 100%;
  margin: 0 auto;
  padding: 0 var(--sp-6);
  display: flex;
  align-items: center;
  gap: var(--sp-4);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-lg);
  font-weight: 600;
  letter-spacing: -0.01em;
  white-space: nowrap;
}

.brand svg {
  width: 20px;
  height: 20px;
  color: var(--accent);
}

.links {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  flex: 1;
  min-width: 0;
  overflow-x: auto;
}

.link {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  height: var(--ctl-h-sm);
  padding: 0 var(--sp-2);
  border-radius: var(--radius-sm);
  font-size: var(--fs-md);
  color: var(--text-2);
  white-space: nowrap;
  transition: color 0.16s var(--ease), background 0.16s var(--ease);
}

.link:hover {
  color: var(--text);
  background: rgba(0, 0, 0, 0.04);
}

.link.active {
  color: var(--text);
  background: rgba(0, 0, 0, 0.05);
  font-weight: 500;
}

.badge {
  min-width: 16px;
  height: 16px;
  padding: 0 5px;
  border-radius: var(--radius-pill);
  background: var(--danger);
  color: #fff;
  font-size: var(--fs-xs);
  font-weight: 600;
  line-height: 16px;
  text-align: center;
}

.status {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  white-space: nowrap;
}

.live {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ok);
  box-shadow: 0 0 0 3px rgba(52, 199, 89, 0.16);
  animation: pulse 2s var(--ease) infinite;
}

.live.error {
  color: var(--danger);
}

.live.error .dot {
  background: var(--danger);
  box-shadow: 0 0 0 3px rgba(255, 59, 48, 0.16);
  animation: none;
}

.updated {
  font-size: var(--fs-sm);
  color: var(--text-3);
}

.user {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.uname {
  font-size: var(--fs-sm);
  font-weight: 500;
}

.logout {
  color: var(--text-2);
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.45;
  }
}

@media (max-width: 1180px) {
  .updated {
    display: none;
  }
}

@media (max-width: 980px) {
  .brand span {
    display: none;
  }
  .live {
    display: none;
  }
}

@media (max-width: 680px) {
  .nav-inner {
    gap: var(--sp-2);
    padding: 0 var(--sp-3);
  }
  .user .uname,
  .user .tag {
    display: none;
  }
}
</style>
