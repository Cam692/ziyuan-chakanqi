<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { get } from '../api'
import TimeSeriesChart from '../components/TimeSeriesChart.vue'
import EmptyState from '../components/EmptyState.vue'
import StatusPill from '../components/StatusPill.vue'
import SegmentedControl from '../components/SegmentedControl.vue'
import { fmtBytes, fmtRate, fmtUptime, level } from '../utils/format'

const route = useRoute()
const instance = computed(() => String(route.query.instance || ''))

const range = ref('1h')
const rangeOptions = [
  { value: '15m', label: '15 分钟' },
  { value: '1h', label: '1 小时' },
  { value: '6h', label: '6 小时' },
  { value: '24h', label: '24 小时' },
  { value: '7d', label: '7 天' }
]

const data = ref(null)
const disk = ref(null)
const forecast = ref(null)
const diagnose = ref(null)
const error = ref('')
const loading = ref(true)
let timer = null

async function load() {
  if (!instance.value) {
    loading.value = false
    return
  }
  try {
    data.value = await get(`/api/host-detail?instance=${encodeURIComponent(instance.value)}&range=${range.value}`)
    error.value = ''
  } catch (err) {
    error.value = err.message || '加载失败'
  } finally {
    loading.value = false
  }
}

async function loadExtras() {
  if (!instance.value) return
  const query = `instance=${encodeURIComponent(instance.value)}`
  const [d, f, g] = await Promise.allSettled([
    get(`/api/host-disk?${query}`),
    get(`/api/host-forecast?${query}`),
    get(`/api/host-diagnose?${query}`)
  ])
  disk.value = d.status === 'fulfilled' ? d.value : null
  forecast.value = f.status === 'fulfilled' ? f.value : null
  diagnose.value = g.status === 'fulfilled' ? g.value : null
}

async function refreshAll() {
  await Promise.all([load(), loadExtras()])
}

onMounted(() => {
  refreshAll()
  timer = window.setInterval(load, 15000)
})

onBeforeUnmount(() => timer && window.clearInterval(timer))
watch(range, load)
watch(instance, refreshAll)

const host = computed(() => data.value?.host || {})
const online = computed(() => Boolean(host.value.online))

const cards = computed(() => {
  const s = data.value?.series || {}
  const last = (arr) => (arr && arr.length ? arr[arr.length - 1][1] : null)
  const pct = (v) => (v === null ? '—' : `${Number(v).toFixed(0)}%`)
  const mb = (v) => (v === null ? '—' : `${Number(v).toFixed(1)} MB/s`)
  return [
    {
      key: 'cpu',
      title: 'CPU 使用率',
      unit: '%',
      max: 100,
      latest: pct(last(s.cpu)),
      series: [{ name: 'CPU', color: '#0071e3', data: s.cpu || [] }]
    },
    {
      key: 'mem',
      title: '内存使用率',
      unit: '%',
      max: 100,
      latest: pct(last(s.mem)),
      series: [{ name: '内存', color: '#5856d6', data: s.mem || [] }]
    },
    {
      key: 'disk',
      title: '磁盘使用率',
      unit: '%',
      max: 100,
      latest: pct(last(s.disk)),
      series: [{ name: '磁盘', color: '#ff9f0a', data: s.disk || [] }]
    },
    {
      key: 'net',
      title: '网络吞吐',
      unit: 'MB/s',
      max: null,
      latest: `↓ ${mb(last(s.rx))} · ↑ ${mb(last(s.tx))}`,
      series: [
        { name: '接收', color: '#34c759', data: s.rx || [] },
        { name: '发送', color: '#0a84ff', data: s.tx || [] }
      ]
    },
    {
      key: 'io',
      title: '磁盘 IO',
      unit: 'MB/s',
      max: null,
      latest: `读 ${mb(last(s.dread))} · 写 ${mb(last(s.dwrite))}`,
      series: [
        { name: '读', color: '#ff9f0a', data: s.dread || [] },
        { name: '写', color: '#5856d6', data: s.dwrite || [] }
      ]
    }
  ]
})

const forecastItems = computed(() => {
  const f = forecast.value
  if (!f) return []
  return [
    { key: 'disk', label: '磁盘使用率' },
    { key: 'mem', label: '内存使用率' }
  ].map((item) => {
    const d = f[item.key] || {}
    const days = d.days_left === null || d.days_left === undefined ? '增长不明显' : `约 ${d.days_left} 天写满`
    return {
      label: item.label,
      level: d.level || 'muted',
      days,
      detail:
        d.current === null || d.current === undefined
          ? '暂无数据'
          : `当前 ${d.current}% · 日均增长 ${d.slope_per_day}%`
    }
  })
})

const info = computed(() => {
  const h = host.value
  return [
    { k: '地址', v: h.instance || '—' },
    { k: '系统', v: h.os === 'windows' ? 'Windows Server' : 'Linux' },
    { k: '分组', v: h.group || '—' },
    { k: '运行时长', v: fmtUptime(h.uptime) },
    { k: '系统负载', v: h.load1 ?? '—' },
    { k: 'CPU 核心', v: h.cores ? `${h.cores} 核` : '—' },
    { k: '内存总量', v: fmtBytes(h.mem_total) },
    { k: '磁盘总量', v: fmtBytes(h.disk_total) }
  ]
})

const hasData = (card) => card.series.some((s) => s.data && s.data.length > 0)
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div class="head-left">
        <RouterLink to="/" class="back">← 返回总览</RouterLink>
        <div class="title-row">
          <h1 class="page-title">{{ host.name || '主机详情' }}</h1>
          <StatusPill v-if="data" :status="online ? 'ok' : 'danger'" :text="online ? '在线' : '离线'" />
        </div>
        <p class="page-desc mono">{{ host.instance || '未指定主机' }}</p>
      </div>
      <div class="row gap-2 head-actions">
        <SegmentedControl v-model="range" :options="rangeOptions" />
        <button class="btn btn-sm" type="button" @click="refreshAll">刷新</button>
      </div>
    </div>

    <div v-if="error" class="error-card card">
      <div>
        <b>数据加载失败</b>
        <p class="muted">{{ error }}</p>
      </div>
      <button class="btn btn-sm" type="button" @click="load">重试</button>
    </div>

    <section v-if="data" class="info card">
      <div v-for="item in info" :key="item.k" class="info-item">
        <span class="ik">{{ item.k }}</span>
        <span class="iv mono">{{ item.v }}</span>
      </div>
    </section>

    <section v-if="forecast || diagnose" class="insight">
      <div v-if="forecast" class="card insight-card">
        <div class="insight-title">容量预测</div>
        <div v-for="item in forecastItems" :key="item.label" class="forecast-row">
          <span class="f-name">{{ item.label }}</span>
          <span class="f-days" :class="item.level">{{ item.days }}</span>
          <span class="f-detail faint">{{ item.detail }}</span>
        </div>
        <p class="insight-note faint">基于近 7 天使用率线性拟合，仅供参考。</p>
      </div>
      <div v-if="diagnose" class="card insight-card">
        <div class="insight-title">故障自诊断</div>
        <div v-for="step in diagnose.steps" :key="step.key" class="step">
          <span class="sdot" :class="step.status" />
          <div class="s-body">
            <span class="s-label">{{ step.label }}</span>
            <span class="s-detail faint">{{ step.detail }}</span>
          </div>
        </div>
        <p class="conclusion">{{ diagnose.conclusion }}</p>
      </div>
    </section>

    <div v-if="data" class="charts">
      <div v-for="card in cards" :key="card.key" class="chart-card card">
        <div class="chart-head">
          <div class="chart-title-row">
            <span class="chart-title">{{ card.title }}</span>
            <span class="chart-latest mono">{{ card.latest }}</span>
          </div>
          <div v-if="card.series.length > 1" class="legend">
            <span v-for="s in card.series" :key="s.name">
              <i :style="{ background: s.color }" />{{ s.name }}
            </span>
          </div>
        </div>
        <TimeSeriesChart v-if="hasData(card)" :series="card.series" :unit="card.unit" :max="card.max" />
        <EmptyState v-else title="暂无数据" desc="主机离线或该指标尚未采集" />
      </div>
    </div>

    <section v-if="disk && disk.partitions.length" class="card partitions">
      <div class="chart-head">
        <div class="chart-title-row">
          <span class="chart-title">磁盘分区</span>
          <span class="chart-latest mono">读 {{ disk.io.read }} MB/s · 写 {{ disk.io.write }} MB/s</span>
        </div>
      </div>
      <table>
        <thead>
          <tr>
            <th>挂载点</th>
            <th>使用率</th>
            <th>已用</th>
            <th>可用</th>
            <th>总量</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="part in disk.partitions" :key="part.mount">
            <td class="mono strong">{{ part.mount }}</td>
            <td>
              <div class="usage">
                <span class="bar">
                  <i :class="level(part.used_pct)" :style="{ width: `${Math.max(2, part.used_pct)}%` }" />
                </span>
                <span class="mono pct">{{ part.used_pct }}%</span>
              </div>
            </td>
            <td class="mono">{{ fmtBytes(part.total - part.avail) }}</td>
            <td class="mono">{{ fmtBytes(part.avail) }}</td>
            <td class="mono">{{ fmtBytes(part.total) }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <div v-if="!loading && !data" class="card">
      <EmptyState
        title="未指定主机"
        :desc="instance ? '主机不存在或已从配置中移除' : '请从总览页点击主机卡片进入详情'"
      />
    </div>
  </main>
</template>

<style scoped>
.head-left {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
}

.back {
  font-size: var(--fs-sm);
  color: var(--accent);
  width: fit-content;
}

.title-row {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.head-actions {
  flex-wrap: wrap;
}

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

.info {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 1px;
  background: var(--border);
  overflow: hidden;
  margin-bottom: var(--sp-4);
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--sp-3) var(--sp-4);
  background: var(--surface);
}

.ik {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.iv {
  font-size: var(--fs-md);
  font-weight: 500;
}

.charts {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: var(--sp-3);
}

.chart-card {
  padding: var(--sp-4);
}

.chart-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  margin-bottom: var(--sp-2);
  flex-wrap: wrap;
}

.chart-title-row {
  display: flex;
  align-items: baseline;
  gap: var(--sp-2);
}

.chart-title {
  font-size: var(--fs-md);
  font-weight: 600;
}

.chart-latest {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.legend {
  display: flex;
  gap: var(--sp-3);
  font-size: var(--fs-xs);
  color: var(--text-2);
}

.legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.legend i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.insight {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: var(--sp-3);
  margin-bottom: var(--sp-4);
}

.insight-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-4);
}

.insight-title {
  font-size: var(--fs-md);
  font-weight: 600;
}

.forecast-row {
  display: flex;
  align-items: baseline;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.f-name {
  min-width: 72px;
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.f-days {
  font-size: var(--fs-md);
  font-weight: 600;
}

.f-days.ok {
  color: #1a8f3a;
}

.f-days.warn {
  color: #a86a00;
}

.f-days.danger {
  color: var(--danger);
}

.f-days.muted {
  color: var(--text-3);
}

.f-detail {
  font-size: var(--fs-xs);
}

.insight-note {
  margin-top: var(--sp-1);
  font-size: var(--fs-xs);
}

.step {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-2);
}

.sdot {
  width: 7px;
  height: 7px;
  margin-top: 6px;
  border-radius: 50%;
  flex: none;
  background: var(--text-3);
}

.sdot.ok {
  background: var(--ok);
}

.sdot.warn {
  background: var(--warn);
}

.sdot.fail {
  background: var(--danger);
}

.sdot.skip {
  background: var(--text-3);
}

.s-body {
  display: flex;
  flex-direction: column;
}

.s-label {
  font-size: var(--fs-sm);
  font-weight: 500;
}

.s-detail {
  font-size: var(--fs-xs);
}

.conclusion {
  margin-top: var(--sp-2);
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.partitions {
  margin-top: var(--sp-3);
  padding: var(--sp-4);
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-md);
  margin-top: var(--sp-2);
}

th {
  text-align: left;
  font-weight: 500;
  font-size: var(--fs-sm);
  color: var(--text-3);
  padding: var(--sp-2) var(--sp-3);
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}

td {
  padding: var(--sp-2) var(--sp-3);
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}

tbody tr:last-child td {
  border-bottom: none;
}

.usage {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.bar {
  width: 120px;
  height: 5px;
  border-radius: var(--radius-pill);
  background: var(--surface-3);
  overflow: hidden;
}

.bar i {
  display: block;
  height: 100%;
  border-radius: var(--radius-pill);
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

.bar i.muted {
  background: var(--text-3);
}

.pct {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

@media (max-width: 980px) {
  .charts {
    grid-template-columns: 1fr;
  }
  .insight {
    grid-template-columns: 1fr;
  }
  .info {
    grid-template-columns: repeat(2, 1fr);
  }
  .partitions {
    overflow-x: auto;
  }
}

@media (max-width: 560px) {
  .info {
    grid-template-columns: 1fr;
  }
}
</style>
