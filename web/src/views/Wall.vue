<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { store } from '../store'
import { level } from '../utils/format'

const router = useRouter()
const now = ref(Date.now())
let clock = null

onMounted(() => {
  clock = window.setInterval(() => (now.value = Date.now()), 1000)
  window.addEventListener('keydown', onKey)
})

onBeforeUnmount(() => {
  clock && window.clearInterval(clock)
  window.removeEventListener('keydown', onKey)
})

function onKey(event) {
  if (event.key === 'Escape') exit()
}

function exit() {
  router.replace('/')
}

const timeText = computed(() => {
  const d = new Date(now.value)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
})

const dateText = computed(() => {
  const d = new Date(now.value)
  const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()]
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} 周${week}`
})

const sortedHosts = computed(() =>
  [...store.hosts].sort((a, b) => Number(a.online === b.online ? 0 : a.online ? -1 : 1) || (b.cpu || 0) - (a.cpu || 0))
)
</script>

<template>
  <main class="wall">
    <header class="wall-head">
      <div class="brand">
        <span class="brand-name">系统资源查看器</span>
        <span class="brand-sub">监控大屏</span>
      </div>
      <div class="clock">
        <span class="time mono">{{ timeText }}</span>
        <span class="date faint">{{ dateText }}</span>
      </div>
      <div class="head-actions">
        <span v-if="store.mock" class="tag">演示数据</span>
        <button class="btn btn-sm" type="button" @click="exit">退出大屏</button>
      </div>
    </header>

    <section class="wall-summary">
      <div class="sum-item">
        <span class="k">在线主机</span>
        <span class="v mono">{{ store.summary.online }}<em>/{{ store.summary.total }}</em></span>
        <span class="s" :class="{ bad: store.summary.offline > 0 }">
          {{ store.summary.offline > 0 ? `${store.summary.offline} 台离线` : '全部在线' }}
        </span>
      </div>
      <div class="sum-item">
        <span class="k">平均 CPU</span>
        <span class="v mono">{{ store.summary.avg_cpu }}<em>%</em></span>
      </div>
      <div class="sum-item">
        <span class="k">平均内存</span>
        <span class="v mono">{{ store.summary.avg_mem }}<em>%</em></span>
      </div>
      <div class="sum-item">
        <span class="k">活跃告警</span>
        <span class="v mono" :class="{ bad: store.summary.critical + store.summary.warning > 0 }">
          {{ store.summary.critical + store.summary.warning }}
        </span>
        <span class="s">严重 {{ store.summary.critical }} · 警告 {{ store.summary.warning }}</span>
      </div>
      <div v-for="group in store.groups.slice(0, 2)" :key="group.name" class="sum-item">
        <span class="k">{{ group.name }}</span>
        <span class="v mono">{{ group.online }}<em>/{{ group.total }}</em></span>
        <span class="s">健康度 {{ group.health }}</span>
      </div>
    </section>

    <section class="wall-grid">
      <div v-for="host in sortedHosts" :key="host.instance" class="tile" :class="{ offline: !host.online }">
        <div class="tile-head">
          <span class="dot" :class="host.online ? 'ok' : 'danger'" />
          <span class="host-name">{{ host.name }}</span>
          <span class="os tag">{{ host.os === 'windows' ? 'WIN' : 'LNX' }}</span>
        </div>
        <div class="tile-sub mono">{{ host.group }} · {{ host.instance }}</div>
        <div class="metrics">
          <div class="metric">
            <span class="m-k">CPU</span>
            <span class="m-v mono" :class="level(host.cpu)">{{ host.online ? `${Math.round(host.cpu)}%` : '—' }}</span>
          </div>
          <div class="metric">
            <span class="m-k">内存</span>
            <span class="m-v mono" :class="level(host.mem)">{{ host.online ? `${Math.round(host.mem)}%` : '—' }}</span>
          </div>
          <div class="metric">
            <span class="m-k">磁盘</span>
            <span class="m-v mono" :class="level(host.disk)">{{ host.online ? `${Math.round(host.disk)}%` : '—' }}</span>
          </div>
        </div>
        <div class="tile-foot">
          <span :class="host.online ? 'online' : 'offline-text'">{{ host.online ? '在线' : '离线' }}</span>
        </div>
      </div>
    </section>

    <footer class="wall-foot faint">
      <span>数据每 3 秒刷新 · 按 Esc 退出大屏</span>
      <span v-if="store.updatedAt" class="mono">最后更新 {{ new Date(store.updatedAt).toLocaleTimeString() }}</span>
    </footer>
  </main>
</template>

<style scoped>
.wall {
  min-height: 100vh;
  padding: var(--sp-5) var(--sp-6);
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  background: var(--bg);
}

.wall-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-4);
  flex-wrap: wrap;
}

.brand {
  display: flex;
  align-items: baseline;
  gap: var(--sp-2);
}

.brand-name {
  font-size: var(--fs-2xl);
  font-weight: 600;
  letter-spacing: -0.02em;
}

.brand-sub {
  font-size: var(--fs-sm);
  color: var(--text-3);
}

.clock {
  display: flex;
  align-items: baseline;
  gap: var(--sp-3);
}

.time {
  font-size: var(--fs-3xl);
  font-weight: 600;
  letter-spacing: -0.02em;
}

.date {
  font-size: var(--fs-sm);
}

.head-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.wall-summary {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 1px;
  background: var(--border);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
}

.sum-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--sp-3) var(--sp-4);
  background: var(--surface);
}

.k {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.v {
  font-size: var(--fs-2xl);
  font-weight: 600;
  letter-spacing: -0.02em;
}

.v em {
  font-style: normal;
  font-size: var(--fs-md);
  font-weight: 400;
  color: var(--text-3);
}

.v.bad {
  color: var(--danger);
}

.s {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.s.bad {
  color: var(--danger);
}

.wall-grid {
  flex: 1;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: var(--sp-3);
  align-content: start;
}

.tile {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-4);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
}

.tile.offline {
  background: var(--surface-2);
  opacity: 0.78;
}

.tile-head {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex: none;
}

.dot.ok {
  background: var(--ok);
  box-shadow: 0 0 0 3px rgba(52, 199, 89, 0.14);
}

.dot.danger {
  background: var(--danger);
  box-shadow: 0 0 0 3px rgba(255, 59, 48, 0.14);
}

.host-name {
  font-size: var(--fs-lg);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tile-sub {
  font-size: var(--fs-xs);
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--sp-2);
  margin-top: var(--sp-1);
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.m-k {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.m-v {
  font-size: var(--fs-xl);
  font-weight: 600;
}

.m-v.ok {
  color: var(--text);
}

.m-v.warn {
  color: #a86a00;
}

.m-v.danger {
  color: var(--danger);
}

.m-v.muted {
  color: var(--text-3);
}

.tile-foot {
  display: flex;
  justify-content: flex-end;
  padding-top: var(--sp-2);
  border-top: 1px solid var(--border);
  font-size: var(--fs-xs);
}

.online {
  color: #1a8f3a;
}

.offline-text {
  color: var(--danger);
}

.wall-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--fs-xs);
}

@media (max-width: 1100px) {
  .wall-summary {
    grid-template-columns: repeat(3, 1fr);
  }
}

@media (max-width: 700px) {
  .wall {
    padding: var(--sp-4);
  }
  .wall-summary {
    grid-template-columns: repeat(2, 1fr);
  }
  .time {
    font-size: var(--fs-2xl);
  }
}
</style>
