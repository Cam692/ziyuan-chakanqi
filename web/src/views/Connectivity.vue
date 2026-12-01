<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { get } from '../api'
import EmptyState from '../components/EmptyState.vue'
import StatusPill from '../components/StatusPill.vue'
import SegmentedControl from '../components/SegmentedControl.vue'
import { fmtLatency, fmtTime } from '../utils/format'

const items = ref([])
const loading = ref(true)
const error = ref('')
const updatedAt = ref(0)
const type = ref('all')
const keyword = ref('')
let timer = null

const typeOptions = [
  { value: 'all', label: '全部' },
  { value: 'icmp', label: 'ICMP' },
  { value: 'tcp', label: 'TCP' },
  { value: 'http', label: 'HTTP' }
]

const typeLabel = { icmp: 'ICMP 连通', tcp: 'TCP 端口', http: 'HTTP 服务' }

async function load() {
  try {
    const data = await get('/api/connectivity')
    items.value = data.items || []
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

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return items.value.filter((item) => {
    const hitType = type.value === 'all' || item.type === type.value
    const hitKw = !kw || `${item.host} ${item.target} ${item.group}`.toLowerCase().includes(kw)
    return hitType && hitKw
  })
})

const stats = computed(() => {
  const total = items.value.length
  const up = items.value.filter((i) => i.up).length
  const latencies = items.value.filter((i) => i.up && i.latency_ms !== null).map((i) => i.latency_ms)
  const avgLatency = latencies.length ? latencies.reduce((a, b) => a + b, 0) / latencies.length : null
  const avgAvail = total
    ? items.value.reduce((sum, i) => sum + (i.availability ?? 0), 0) / total
    : 100
  return { total, up, down: total - up, avgLatency, avgAvail }
})

function availLevel(value) {
  if (value >= 99) return 'ok'
  if (value >= 90) return 'warn'
  return 'danger'
}
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">网络连通性</h1>
        <p class="page-desc">ICMP 存活、TCP 端口与 HTTP 服务探测，每 10 秒自动刷新</p>
      </div>
      <div class="row gap-2">
        <span v-if="updatedAt" class="faint updated mono">{{ fmtTime(updatedAt) }}</span>
        <button class="btn btn-sm" type="button" @click="load">立即探测</button>
      </div>
    </div>

    <div v-if="error" class="error-card card">
      <div>
        <b>探测数据加载失败</b>
        <p class="muted">{{ error }}</p>
      </div>
      <button class="btn btn-sm" type="button" @click="load">重试</button>
    </div>

    <section class="summary card">
      <div class="cell">
        <span class="k">探测目标</span>
        <span class="v num">{{ stats.total }}</span>
      </div>
      <div class="cell">
        <span class="k">可达</span>
        <span class="v num ok">{{ stats.up }}</span>
      </div>
      <div class="cell">
        <span class="k">异常</span>
        <span class="v num" :class="{ bad: stats.down > 0 }">{{ stats.down }}</span>
      </div>
      <div class="cell">
        <span class="k">平均延迟</span>
        <span class="v num">{{ fmtLatency(stats.avgLatency) }}</span>
      </div>
      <div class="cell">
        <span class="k">平均可用率</span>
        <span class="v num">{{ stats.avgAvail.toFixed(1) }}%</span>
      </div>
    </section>

    <div class="section-head">
      <div class="section-title">
        探测明细
        <span class="section-count">{{ filtered.length }} 项</span>
      </div>
      <div class="row gap-2 toolbar">
        <SegmentedControl v-model="type" :options="typeOptions" />
        <input v-model="keyword" class="input search" placeholder="搜索主机 / 地址" />
      </div>
    </div>

    <div v-if="filtered.length" class="table-card card">
      <table>
        <thead>
          <tr>
            <th>主机</th>
            <th>探测目标</th>
            <th>类型</th>
            <th>分组</th>
            <th>状态</th>
            <th>延迟</th>
            <th>5 分钟可用率</th>
            <th>HTTP</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in filtered" :key="item.id">
            <td class="strong">{{ item.host }}</td>
            <td class="mono addr">{{ item.target }}</td>
            <td><span class="tag">{{ typeLabel[item.type] || item.type }}</span></td>
            <td class="muted">{{ item.group }}</td>
            <td>
              <StatusPill :status="item.up ? 'ok' : 'danger'" :text="item.up ? '可达' : '不可达'" />
            </td>
            <td class="mono">{{ fmtLatency(item.latency_ms) }}</td>
            <td>
              <div class="avail">
                <span class="bar">
                  <i :class="availLevel(item.availability)" :style="{ width: `${Math.max(2, item.availability)}%` }" />
                </span>
                <span class="mono pct">{{ Number(item.availability).toFixed(1) }}%</span>
              </div>
            </td>
            <td class="mono">{{ item.http_code ?? '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-else class="card">
      <EmptyState
        :title="loading ? '正在探测…' : '没有匹配的探测目标'"
        :desc="loading ? '' : '在「主机管理」中为主机配置 ICMP / TCP / HTTP 探测。'"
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
  grid-template-columns: repeat(5, 1fr);
  overflow: hidden;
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

.v.ok {
  color: #1a8f3a;
}

.v.bad {
  color: var(--danger);
}

.toolbar {
  flex-wrap: wrap;
}

.search {
  width: 190px;
}

.table-card {
  overflow: hidden;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-md);
}

th {
  text-align: left;
  font-weight: 500;
  font-size: var(--fs-sm);
  color: var(--text-3);
  padding: var(--sp-3) var(--sp-4);
  background: var(--surface-2);
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}

td {
  padding: var(--sp-3) var(--sp-4);
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}

tbody tr:last-child td {
  border-bottom: none;
}

tbody tr {
  transition: background 0.14s var(--ease);
}

tbody tr:hover {
  background: var(--surface-2);
}

.strong {
  font-weight: 500;
}

.addr {
  color: var(--text-2);
  font-size: var(--fs-sm);
}

.avail {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.bar {
  width: 64px;
  height: 4px;
  border-radius: var(--radius-pill);
  background: var(--surface-3);
  overflow: hidden;
}

.bar i {
  display: block;
  height: 100%;
  border-radius: var(--radius-pill);
  transition: width 0.4s var(--ease);
}

.bar i.ok {
  background: var(--ok);
}

.bar i.warn {
  background: var(--warn);
}

.bar i.danger {
  background: var(--danger);
}

.pct {
  font-size: var(--fs-sm);
  color: var(--text-2);
  min-width: 44px;
}

@media (max-width: 900px) {
  .summary {
    grid-template-columns: repeat(2, 1fr);
  }
  .cell:nth-child(3),
  .cell:nth-child(5) {
    border-left: none;
  }
  .cell:nth-child(3),
  .cell:nth-child(4),
  .cell:nth-child(5) {
    border-top: 1px solid var(--border);
  }
}

@media (max-width: 760px) {
  .table-card {
    overflow-x: auto;
  }
  table {
    min-width: 760px;
  }
  .search {
    flex: 1;
    width: auto;
    min-width: 0;
  }
}
</style>
