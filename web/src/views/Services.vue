<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { get } from '../api'
import EmptyState from '../components/EmptyState.vue'
import StatusPill from '../components/StatusPill.vue'
import { fmtLatency, fmtTime } from '../utils/format'

const services = ref([])
const loading = ref(true)
const error = ref('')
const updatedAt = ref(0)
let timer = null

async function load() {
  try {
    const data = await get('/api/services')
    services.value = data.services || []
    updatedAt.value = data.timestamp || Date.now()
    error.value = ''
  } catch (err) {
    error.value = err.message || '加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  load()
  timer = window.setInterval(load, 10000)
})

onBeforeUnmount(() => timer && window.clearInterval(timer))

const stats = computed(() => {
  const total = services.value.length
  const down = services.value.filter((s) => s.down > 0).length
  const targets = services.value.reduce((sum, s) => sum + s.total, 0)
  const avail = total ? services.value.reduce((sum, s) => sum + s.availability, 0) / total : 100
  return { total, down, targets, avail }
})

function level(service) {
  if (service.down === 0) return 'ok'
  if (service.up / Math.max(1, service.total) >= 0.5) return 'warn'
  return 'danger'
}
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">服务可用性</h1>
        <p class="page-desc">按服务类型聚合所有探测目标，每 10 秒自动刷新</p>
      </div>
      <div class="row gap-2">
        <span v-if="updatedAt" class="faint updated mono">{{ fmtTime(updatedAt) }}</span>
        <button class="btn btn-sm" type="button" @click="load">立即刷新</button>
      </div>
    </div>

    <div v-if="error" class="error-card card">
      <div>
        <b>服务数据加载失败</b>
        <p class="muted">{{ error }}</p>
      </div>
      <button class="btn btn-sm" type="button" @click="load">重试</button>
    </div>

    <section class="summary card">
      <div class="cell">
        <span class="k">服务类型</span>
        <span class="v num">{{ stats.total }}</span>
      </div>
      <div class="cell">
        <span class="k">探测目标</span>
        <span class="v num">{{ stats.targets }}</span>
      </div>
      <div class="cell">
        <span class="k">异常服务</span>
        <span class="v num" :class="{ bad: stats.down > 0 }">{{ stats.down }}</span>
      </div>
      <div class="cell">
        <span class="k">平均可用率</span>
        <span class="v num">{{ stats.avail.toFixed(1) }}%</span>
      </div>
    </section>

    <div v-if="services.length" class="service-grid">
      <section v-for="service in services" :key="service.name" class="service card">
        <div class="service-head">
          <span class="service-name">{{ service.name }}</span>
          <StatusPill :status="level(service)" :text="service.down ? `${service.down} 个异常` : '全部正常'" />
        </div>
        <div class="service-meta">
          <span>{{ service.up }}/{{ service.total }} 可达</span>
          <span>平均延迟 {{ fmtLatency(service.avg_latency) }}</span>
          <span>可用率 {{ service.availability }}%</span>
        </div>
        <div class="targets">
          <div v-for="target in service.targets" :key="`${target.host}-${target.target}`" class="target">
            <span class="tdot" :class="target.up ? 'ok' : 'danger'" />
            <span class="thost">{{ target.host }}</span>
            <span class="ttarget mono">{{ target.target }}</span>
            <span class="tlat mono">{{ fmtLatency(target.latency_ms) }}</span>
          </div>
        </div>
      </section>
    </div>
    <div v-else class="card">
      <EmptyState
        :title="loading ? '正在汇总服务…' : '还没有可用的服务探测'"
        :desc="loading ? '' : '在「主机管理」中为主机配置 TCP / HTTP 探测即可看到聚合视图。'"
      />
    </div>
  </main>
</template>

<style scoped>
.error-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-4);
  padding: var(--sp-4);
  margin-bottom: var(--sp-4);
  background: var(--danger-soft);
  border-color: #ffd7d4;
}

.error-card b {
  color: #c9241b;
}

.error-card p {
  margin-top: 2px;
  font-size: var(--fs-sm);
}

.updated {
  font-size: var(--fs-sm);
}

.summary {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  overflow: hidden;
  margin-bottom: var(--sp-5);
}

.cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--sp-4) var(--sp-5);
  border-left: 1px solid var(--border);
}

.cell:first-child {
  border-left: none;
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

.v.bad {
  color: var(--danger);
}

.service-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: var(--sp-3);
}

.service {
  padding: var(--sp-4);
}

.service-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.service-name {
  font-size: var(--fs-md);
  font-weight: 600;
}

.service-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-3);
  margin: var(--sp-2) 0 var(--sp-3);
  font-size: var(--fs-xs);
  color: var(--text-3);
  font-variant-numeric: tabular-nums;
}

.targets {
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--border);
}

.target {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: var(--sp-2) 0;
  border-bottom: 1px solid var(--border);
  font-size: var(--fs-sm);
}

.target:last-child {
  border-bottom: none;
}

.tdot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex: none;
}

.tdot.ok {
  background: var(--ok);
}

.tdot.danger {
  background: var(--danger);
}

.thost {
  font-weight: 500;
  white-space: nowrap;
}

.ttarget {
  color: var(--text-3);
  font-size: var(--fs-xs);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tlat {
  margin-left: auto;
  color: var(--text-2);
  font-size: var(--fs-xs);
  white-space: nowrap;
}

@media (max-width: 760px) {
  .summary {
    grid-template-columns: repeat(2, 1fr);
  }
  .cell:nth-child(3) {
    border-left: none;
  }
  .cell:nth-child(3),
  .cell:nth-child(4) {
    border-top: 1px solid var(--border);
  }
}
</style>
