<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { get } from '../api'
import EmptyState from '../components/EmptyState.vue'
import SegmentedControl from '../components/SegmentedControl.vue'
import { fmtDateTime, fmtPercent, fmtUptime } from '../utils/format'

const range = ref('24h')
const data = ref(null)
const loading = ref(true)
const error = ref('')

const rangeOptions = [
  { value: '24h', label: '今日' },
  { value: '7d', label: '本周' }
]

async function load() {
  loading.value = true
  try {
    data.value = await get(`/api/report?range=${range.value}`)
    error.value = ''
  } catch (err) {
    error.value = err.message || '加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(range, load)

const summary = computed(() => data.value?.summary || {})
const hosts = computed(() => data.value?.hosts || [])

function cellClass(value, warnAt = 75, dangerAt = 90) {
  if (value === null || value === undefined) return ''
  if (value >= dangerAt) return 'danger'
  if (value >= warnAt) return 'warn'
  return ''
}

function exportCsv() {
  if (!hosts.value.length) return
  const header = ['主机', '地址', '分组', '系统', '在线', '平均CPU(%)', '峰值CPU(%)', '平均内存(%)', '峰值内存(%)', '磁盘(%)', '告警次数', '可用率(%)', '运行时长']
  const lines = hosts.value.map((row) =>
    [
      row.name,
      row.address,
      row.group,
      row.os === 'windows' ? 'Windows' : 'Linux',
      row.online ? '在线' : '离线',
      row.avg_cpu ?? '',
      row.max_cpu ?? '',
      row.avg_mem ?? '',
      row.max_mem ?? '',
      row.disk ?? '',
      row.alerts ?? 0,
      row.availability ?? '',
      row.uptime ? fmtUptime(row.uptime) : ''
    ].join(',')
  )
  const csv = `\uFEFF${[header.join(','), ...lines].join('\r\n')}`
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  const stamp = new Date().toISOString().slice(0, 10)
  link.href = url
  link.download = `资源报表-${range.value === '7d' ? '本周' : '今日'}-${stamp}.csv`
  link.click()
  URL.revokeObjectURL(url)
}

function printReport() {
  window.print()
}
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">报表</h1>
        <p class="page-desc">按日 / 周汇总资源使用、告警次数与探测可用率，可导出 CSV 或打印</p>
      </div>
      <div class="row gap-2 no-print">
        <SegmentedControl v-model="range" :options="rangeOptions" />
        <button class="btn btn-sm" type="button" :disabled="!hosts.length" @click="exportCsv">导出 CSV</button>
        <button class="btn btn-sm" type="button" @click="printReport">打印</button>
      </div>
    </div>

    <div v-if="error" class="error-card card">
      <div>
        <b>报表加载失败</b>
        <p class="muted">{{ error }}</p>
      </div>
      <button class="btn btn-sm" type="button" @click="load">重试</button>
    </div>

    <section class="summary card">
      <div class="cell">
        <span class="k">主机总数</span>
        <span class="v num">{{ summary.total ?? '—' }}</span>
      </div>
      <div class="cell">
        <span class="k">在线主机</span>
        <span class="v num">{{ summary.online ?? '—' }}</span>
      </div>
      <div class="cell">
        <span class="k">平均 CPU</span>
        <span class="v num">{{ fmtPercent(summary.avg_cpu) }}</span>
      </div>
      <div class="cell">
        <span class="k">平均内存</span>
        <span class="v num">{{ fmtPercent(summary.avg_mem) }}</span>
      </div>
      <div class="cell">
        <span class="k">告警次数</span>
        <span class="v num" :class="{ bad: (summary.alerts || 0) > 0 }">{{ summary.alerts ?? 0 }}</span>
      </div>
      <div class="cell">
        <span class="k">探测可用率</span>
        <span class="v num">{{ fmtPercent(summary.availability, 1) }}</span>
      </div>
    </section>

    <div class="section-head">
      <div class="section-title">
        主机明细
        <span class="section-count">{{ hosts.length }} 台</span>
      </div>
      <span v-if="data?.generatedAt" class="faint updated mono">生成于 {{ fmtDateTime(data.generatedAt) }}</span>
    </div>

    <div v-if="hosts.length" class="table-card card">
      <table>
        <thead>
          <tr>
            <th>主机</th>
            <th>分组</th>
            <th>状态</th>
            <th>平均 CPU</th>
            <th>峰值 CPU</th>
            <th>平均内存</th>
            <th>峰值内存</th>
            <th>磁盘</th>
            <th>告警</th>
            <th>可用率</th>
            <th>运行时长</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in hosts" :key="row.address">
            <td>
              <div class="host-name">{{ row.name }}</div>
              <div class="host-addr mono">{{ row.address }}</div>
            </td>
            <td class="muted">{{ row.group }}</td>
            <td>
              <span class="state" :class="row.online ? 'ok' : 'danger'">
                <i />{{ row.online ? '在线' : '离线' }}
              </span>
            </td>
            <td class="mono" :class="cellClass(row.avg_cpu)">{{ fmtPercent(row.avg_cpu) }}</td>
            <td class="mono" :class="cellClass(row.max_cpu)">{{ fmtPercent(row.max_cpu) }}</td>
            <td class="mono" :class="cellClass(row.avg_mem)">{{ fmtPercent(row.avg_mem) }}</td>
            <td class="mono" :class="cellClass(row.max_mem)">{{ fmtPercent(row.max_mem) }}</td>
            <td class="mono" :class="cellClass(row.disk, 80, 90)">{{ fmtPercent(row.disk) }}</td>
            <td class="mono">{{ row.alerts }}</td>
            <td class="mono">{{ fmtPercent(row.availability, 1) }}</td>
            <td class="mono muted">{{ row.uptime ? fmtUptime(row.uptime) : '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-else class="card">
      <EmptyState :title="loading ? '正在生成报表…' : '暂无报表数据'" desc="请确认后端与 Prometheus 正常，或主机清单不为空。" />
    </div>

    <p class="foot faint">数据口径：CPU / 内存取区间平均值与峰值，磁盘取当前根分区使用率，告警次数来自告警历史库。</p>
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

.summary {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  overflow: hidden;
}

.cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--sp-4);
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

.updated {
  font-size: var(--fs-sm);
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

tbody tr:hover {
  background: var(--surface-2);
}

.host-name {
  font-weight: 500;
}

.host-addr {
  font-size: var(--fs-xs);
  color: var(--text-3);
}

.state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--fs-sm);
}

.state i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.state.ok {
  color: #1a8f3a;
}

.state.danger {
  color: var(--danger);
}

td.warn {
  color: #a86a00;
}

td.danger {
  color: var(--danger);
  font-weight: 600;
}

.foot {
  margin-top: var(--sp-3);
  font-size: var(--fs-xs);
}

@media (max-width: 980px) {
  .summary {
    grid-template-columns: repeat(3, 1fr);
  }
  .cell:nth-child(4) {
    border-left: none;
  }
  .cell:nth-child(4),
  .cell:nth-child(5),
  .cell:nth-child(6) {
    border-top: 1px solid var(--border);
  }
  .table-card {
    overflow-x: auto;
  }
  table {
    min-width: 900px;
  }
}

@media print {
  .no-print {
    display: none;
  }
}
</style>
