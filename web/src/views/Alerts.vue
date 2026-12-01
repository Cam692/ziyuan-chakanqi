<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { get, post, del } from '../api'
import { store } from '../store'
import { can } from '../session'
import EmptyState from '../components/EmptyState.vue'
import StatusPill from '../components/StatusPill.vue'
import SegmentedControl from '../components/SegmentedControl.vue'
import { durationSince, fmtDateTime, fmtDuration, fmtTime } from '../utils/format'

const tab = ref('active')
const tabs = [
  { value: 'active', label: '活跃告警' },
  { value: 'history', label: '历史记录' },
  { value: 'silences', label: '静默规则' }
]

const meta = {
  critical: { label: '严重', status: 'danger' },
  warning: { label: '警告', status: 'warn' },
  info: { label: '提示', status: 'muted' }
}

const counts = computed(() => ({
  critical: store.alerts.filter((a) => a.severity === 'critical' && !a.silenced).length,
  warning: store.alerts.filter((a) => a.severity === 'warning' && !a.silenced).length,
  info: store.alerts.filter((a) => a.severity === 'info' && !a.silenced).length,
  silenced: store.summary.silenced || 0
}))

const history = ref([])
const historyRange = ref('24h')
const historyLoading = ref(false)
const historyError = ref('')

async function loadHistory() {
  historyLoading.value = true
  try {
    const data = await get(`/api/alert-history?range=${historyRange.value}`)
    history.value = data.items || []
    historyError.value = ''
  } catch (err) {
    historyError.value = err.message || '加载失败'
  } finally {
    historyLoading.value = false
  }
}

const silences = ref([])
const silenceError = ref('')
const silenceForm = reactive({ host: '', minutes: 60, note: '' })
const silenceSaving = ref(false)
const message = ref(null)

async function loadSilences() {
  try {
    const data = await get('/api/silences')
    silences.value = data.items || []
    silenceError.value = ''
  } catch (err) {
    silenceError.value = err.message || '加载失败'
  }
}

async function createSilence() {
  message.value = null
  if (!silenceForm.host.trim()) {
    message.value = { type: 'error', text: '请填写要静默的主机' }
    return
  }
  silenceSaving.value = true
  try {
    await post('/api/silences', {
      host: silenceForm.host.trim(),
      minutes: Number(silenceForm.minutes),
      note: silenceForm.note.trim()
    })
    message.value = { type: 'ok', text: `已静默 ${silenceForm.host}` }
    silenceForm.host = ''
    silenceForm.note = ''
    await loadSilences()
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  } finally {
    silenceSaving.value = false
  }
}

async function quickSilence(alert) {
  try {
    await post('/api/silences', {
      host: alert.host || alert.instance,
      minutes: 60,
      note: `${alert.name} 快速静默`
    })
    message.value = { type: 'ok', text: `已静默 ${alert.host || alert.instance} 60 分钟` }
    await loadSilences()
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  }
}

async function removeSilence(item) {
  try {
    await del(`/api/silences/${item.id}`)
    await loadSilences()
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  }
}

function remaining(ts) {
  const diff = Math.max(0, Number(ts) - Date.now())
  const minutes = Math.ceil(diff / 60000)
  if (minutes >= 60) return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分`
  return `${minutes} 分钟`
}

watch(tab, (value) => {
  message.value = null
  if (value === 'history') loadHistory()
  if (value === 'silences') loadSilences()
})

watch(historyRange, () => {
  if (tab.value === 'history') loadHistory()
})

onMounted(() => {
  if (tab.value === 'history') loadHistory()
})
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">告警</h1>
        <p class="page-desc">活跃告警随总览每 3 秒刷新，历史与静默独立管理</p>
      </div>
      <div class="row gap-2">
        <span v-if="store.updatedAt" class="faint updated mono">更新于 {{ fmtTime(store.updatedAt) }}</span>
      </div>
    </div>

    <div v-if="store.error" class="error-card card">
      <div>
        <b>无法获取告警数据</b>
        <p class="muted">{{ store.error }}</p>
      </div>
    </div>

    <section class="summary card">
      <div class="cell">
        <span class="k">严重</span>
        <span class="v num" :class="{ bad: counts.critical > 0 }">{{ counts.critical }}</span>
      </div>
      <div class="cell">
        <span class="k">警告</span>
        <span class="v num warn">{{ counts.warning }}</span>
      </div>
      <div class="cell">
        <span class="k">提示</span>
        <span class="v num">{{ counts.info }}</span>
      </div>
      <div class="cell">
        <span class="k">已静默</span>
        <span class="v num">{{ counts.silenced }}</span>
      </div>
    </section>

    <div class="section-head">
      <div class="section-title">告警中心</div>
      <SegmentedControl v-model="tab" :options="tabs" />
    </div>

    <div v-if="message" class="message card" :class="message.type">
      <span>{{ message.text }}</span>
      <button class="close" type="button" @click="message = null">×</button>
    </div>

    <!-- 活跃告警 -->
    <template v-if="tab === 'active'">
      <div v-if="store.alerts.length" class="alert-list">
        <div
          v-for="(alert, index) in store.alerts"
          :key="`${alert.name}-${alert.instance}-${index}`"
          class="alert-row card"
          :class="{ dim: alert.silenced }"
        >
          <StatusPill :status="meta[alert.severity]?.status || 'muted'" :text="meta[alert.severity]?.label || alert.severity" />
          <div class="body">
            <div class="title">
              {{ alert.summary }}
              <span v-if="alert.silenced" class="tag">已静默</span>
            </div>
            <div class="desc muted">{{ alert.description }}</div>
          </div>
          <div class="side">
            <span class="host mono">{{ alert.host || alert.instance }}</span>
            <span class="dur faint">持续 {{ durationSince(alert.activeAt) }}</span>
            <button v-if="can('operator') && !alert.silenced" class="btn btn-sm" type="button" @click="quickSilence(alert)">
              静默 1 小时
            </button>
          </div>
        </div>
      </div>
      <div v-else class="card">
        <EmptyState
          :title="store.loading ? '正在加载告警…' : '当前没有活跃告警'"
          :desc="store.loading ? '' : '所有主机与探测目标均处于正常状态。'"
        />
      </div>
    </template>

    <!-- 历史记录 -->
    <template v-else-if="tab === 'history'">
      <div class="row gap-2 sub-toolbar">
        <SegmentedControl v-model="historyRange" :options="[{ value: '24h', label: '近 24 小时' }, { value: '7d', label: '近 7 天' }]" />
        <button class="btn btn-sm" type="button" @click="loadHistory">刷新</button>
      </div>
      <div v-if="historyError" class="error-card card">
        <div>
          <b>历史记录加载失败</b>
          <p class="muted">{{ historyError }}</p>
        </div>
        <button class="btn btn-sm" type="button" @click="loadHistory">重试</button>
      </div>
      <div v-if="history.length" class="table-card card">
        <table>
          <thead>
            <tr>
              <th>告警</th>
              <th>主机</th>
              <th>级别</th>
              <th>开始时间</th>
              <th>结束时间</th>
              <th>持续时长</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in history" :key="item.id">
              <td class="strong">{{ item.summary || item.name }}</td>
              <td class="mono">{{ item.host }}</td>
              <td><span class="tag">{{ meta[item.severity]?.label || item.severity }}</span></td>
              <td class="mono">{{ fmtDateTime(item.startedAt) }}</td>
              <td class="mono">{{ item.endedAt ? fmtDateTime(item.endedAt) : '—' }}</td>
              <td class="mono">{{ fmtDuration(item.duration) }}</td>
              <td>
                <StatusPill :status="item.ongoing ? 'danger' : 'ok'" :text="item.ongoing ? '进行中' : '已恢复'" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card">
        <EmptyState :title="historyLoading ? '正在加载历史…' : '暂无历史告警'" desc="告警产生与恢复会自动记录到历史库。" />
      </div>
    </template>

    <!-- 静默规则 -->
    <template v-else>
      <section v-if="can('operator')" class="silence-form card">
        <div class="form-grid">
          <label class="field">
            <span class="label">主机名称</span>
            <input v-model="silenceForm.host" class="input" placeholder="如 web-01" />
          </label>
          <label class="field">
            <span class="label">静默时长</span>
            <select v-model.number="silenceForm.minutes" class="select">
              <option :value="30">30 分钟</option>
              <option :value="60">1 小时</option>
              <option :value="240">4 小时</option>
              <option :value="1440">24 小时</option>
            </select>
          </label>
          <label class="field grow-field">
            <span class="label">备注</span>
            <input v-model="silenceForm.note" class="input" placeholder="如 计划内维护" />
          </label>
          <button class="btn btn-primary btn-sm" type="button" :disabled="silenceSaving" @click="createSilence">
            {{ silenceSaving ? '保存中…' : '添加静默' }}
          </button>
        </div>
      </section>

      <div v-if="silenceError" class="error-card card">
        <div>
          <b>静默规则加载失败</b>
          <p class="muted">{{ silenceError }}</p>
        </div>
        <button class="btn btn-sm" type="button" @click="loadSilences">重试</button>
      </div>

      <div v-if="silences.length" class="table-card card">
        <table>
          <thead>
            <tr>
              <th>主机</th>
              <th>状态</th>
              <th>剩余时间</th>
              <th>备注</th>
              <th>创建人</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in silences" :key="item.id">
              <td class="strong mono">{{ item.host }}</td>
              <td>
                <StatusPill :status="item.active ? 'warn' : 'muted'" :text="item.active ? '静默中' : '已过期'" />
              </td>
              <td class="mono">{{ item.active ? remaining(item.expires_at) : '—' }}</td>
              <td class="muted">{{ item.note || '—' }}</td>
              <td class="muted">{{ item.created_by || '—' }}</td>
              <td class="right">
                <button v-if="can('operator')" class="btn btn-sm btn-danger" type="button" @click="removeSilence(item)">
                  解除
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card">
        <EmptyState title="没有静默规则" desc="维护窗口可先静默主机，避免告警刷屏。" />
      </div>
    </template>
  </main>
</template>

<style scoped>
.updated {
  font-size: var(--fs-sm);
}

.error-card {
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
  grid-template-columns: repeat(4, 1fr);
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

.v.bad {
  color: var(--danger);
}

.v.warn {
  color: var(--warn);
}

.message {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  padding: var(--sp-3) var(--sp-4);
  margin-bottom: var(--sp-3);
  font-size: var(--fs-sm);
}

.message.ok {
  background: var(--ok-soft);
  border-color: #c9efd5;
  color: #1a8f3a;
}

.message.error {
  background: var(--danger-soft);
  border-color: #ffd7d4;
  color: #c9241b;
}

.close {
  font-size: var(--fs-lg);
  line-height: 1;
  color: var(--text-3);
}

.alert-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.alert-row {
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  padding: var(--sp-3) var(--sp-4);
}

.alert-row.dim {
  opacity: 0.62;
}

.body {
  flex: 1;
  min-width: 0;
}

.title {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-md);
  font-weight: 500;
}

.desc {
  margin-top: 2px;
  font-size: var(--fs-sm);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--sp-1);
  text-align: right;
}

.host {
  font-size: var(--fs-sm);
}

.dur {
  font-size: var(--fs-xs);
}

.sub-toolbar {
  margin-bottom: var(--sp-3);
  flex-wrap: wrap;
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

.right {
  text-align: right;
}

.strong {
  font-weight: 500;
}

.silence-form {
  padding: var(--sp-4);
  margin-bottom: var(--sp-3);
}

.form-grid {
  display: flex;
  align-items: flex-end;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.grow-field {
  flex: 1;
  min-width: 160px;
}

.label {
  font-size: var(--fs-sm);
  color: var(--text-2);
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
  .alert-row {
    flex-wrap: wrap;
    gap: var(--sp-2);
  }
  .side {
    align-items: flex-start;
    text-align: left;
    width: 100%;
    flex-direction: row;
    gap: var(--sp-3);
    flex-wrap: wrap;
  }
  .table-card {
    overflow-x: auto;
  }
  table {
    min-width: 640px;
  }
}
</style>
