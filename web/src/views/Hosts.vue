<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { get, post, del } from '../api'
import { store } from '../store'
import { can } from '../session'
import EmptyState from '../components/EmptyState.vue'
import StatusPill from '../components/StatusPill.vue'

const hosts = ref([])
const loading = ref(true)
const error = ref('')
const panel = ref('')
const submitting = ref(false)
const message = ref(null)
const confirmId = ref('')

const form = reactive({
  name: '',
  address: '',
  os: 'linux',
  group: '默认',
  icmp: true,
  tcp: false,
  tcpPort: 22,
  http: false,
  httpPort: 80,
  httpPath: '/'
})

const bulkText = ref('')
const bulkSaving = ref(false)
const bulkResult = ref(null)
const discoverCidr = ref('10.10.1.0/24')
const scanning = ref(false)
const scanResult = ref(null)
const selected = ref([])

async function load() {
  try {
    const data = await get('/api/hosts')
    hosts.value = data.hosts || []
    error.value = ''
  } catch (err) {
    error.value = err.message || '加载失败'
  } finally {
    loading.value = false
  }
}

function resetForm() {
  Object.assign(form, {
    name: '',
    address: '',
    os: 'linux',
    group: '默认',
    icmp: true,
    tcp: false,
    tcpPort: 22,
    http: false,
    httpPort: 80,
    httpPath: '/'
  })
}

function togglePanel(name) {
  panel.value = panel.value === name ? '' : name
  message.value = null
}

function probeText(probe) {
  if (probe.type === 'icmp') return 'ICMP'
  if (probe.type === 'http') return `HTTP ${probe.port}${probe.path || ''}`
  return `TCP ${probe.port}`
}

async function submit() {
  message.value = null
  if (!form.name.trim() || !form.address.trim()) {
    message.value = { type: 'error', text: '请填写主机名称与地址' }
    return
  }
  const probes = []
  if (form.icmp) probes.push({ type: 'icmp' })
  if (form.tcp) probes.push({ type: 'tcp', port: Number(form.tcpPort) })
  if (form.http) probes.push({ type: 'http', port: Number(form.httpPort), path: form.httpPath || '/' })
  if (!probes.length) {
    message.value = { type: 'error', text: '请至少勾选一项探测' }
    return
  }

  submitting.value = true
  try {
    await post('/api/hosts', {
      name: form.name.trim(),
      address: form.address.trim(),
      os: form.os,
      group: form.group.trim() || '默认',
      probes
    })
    message.value = { type: 'ok', text: '主机已添加，采集配置 10 秒内自动生效' }
    panel.value = ''
    resetForm()
    await load()
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  } finally {
    submitting.value = false
  }
}

function parseBulk(text) {
  const rows = []
  const errors = []
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    if (!line || line.startsWith('#')) continue
    const parts = line.split(/[,，\t]/).map((s) => s.trim())
    const [address, name, os, group] = parts
    if (!address || !/^[A-Za-z0-9_.:-]+$/.test(address)) {
      errors.push(line)
      continue
    }
    const osValue = (os || '').toLowerCase().includes('win') ? 'windows' : 'linux'
    rows.push({
      name: name || address,
      address,
      os: osValue,
      group: group || '默认',
      probes: [{ type: 'icmp' }]
    })
  }
  return { rows, errors }
}

const bulkRows = computed(() => parseBulk(bulkText.value).rows)
const bulkErrorRows = computed(() => parseBulk(bulkText.value).errors)

async function submitBulk() {
  message.value = null
  if (!bulkRows.value.length) {
    message.value = { type: 'error', text: '没有解析到有效主机，请检查格式' }
    return
  }
  bulkSaving.value = true
  try {
    const result = await post('/api/hosts/bulk', { hosts: bulkRows.value })
    bulkResult.value = result
    message.value = {
      type: 'ok',
      text: `导入完成：新增 ${result.created.length} 台，跳过 ${result.skipped.length} 台，异常 ${result.errors.length} 条`
    }
    bulkText.value = ''
    await load()
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  } finally {
    bulkSaving.value = false
  }
}

async function scan() {
  message.value = null
  scanning.value = true
  scanResult.value = null
  selected.value = []
  try {
    scanResult.value = await post('/api/discover', { cidr: discoverCidr.value.trim() })
    message.value = { type: 'ok', text: `扫描完成，发现 ${scanResult.value.found.length} 台采集器主机` }
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  } finally {
    scanning.value = false
  }
}

async function addSelected() {
  message.value = null
  const found = scanResult.value?.found || []
  const rows = found
    .filter((row) => selected.value.includes(row.address))
    .map((row) => ({
      name: row.address,
      address: row.address,
      os: row.os_guess === 'windows' ? 'windows' : 'linux',
      group: '默认',
      probes: [{ type: 'icmp' }]
    }))
  if (!rows.length) return
  try {
    const result = await post('/api/hosts/bulk', { hosts: rows })
    message.value = {
      type: 'ok',
      text: `已添加 ${result.created.length} 台，跳过 ${result.skipped.length} 台`
    }
    selected.value = []
    await load()
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  }
}

async function removeHost(host) {
  try {
    await del(`/api/hosts/${encodeURIComponent(host.id || host.name)}`)
    confirmId.value = ''
    message.value = { type: 'ok', text: `已移除 ${host.name}` }
    await load()
  } catch (err) {
    message.value = { type: 'error', text: err.message }
  }
}

onMounted(load)
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">主机管理</h1>
        <p class="page-desc">维护监控主机清单，保存后 Prometheus 自动加载，无需重启</p>
      </div>
      <div v-if="can('operator')" class="row gap-2 head-actions">
        <button class="btn btn-sm" :class="{ 'btn-primary': panel === 'form' }" type="button" @click="togglePanel('form')">
          + 添加主机
        </button>
        <button class="btn btn-sm" :class="{ 'btn-primary': panel === 'bulk' }" type="button" @click="togglePanel('bulk')">
          批量导入
        </button>
        <button class="btn btn-sm" :class="{ 'btn-primary': panel === 'discover' }" type="button" @click="togglePanel('discover')">
          网段扫描
        </button>
      </div>
    </div>

    <div v-if="message" class="message card" :class="message.type">
      <span>{{ message.text }}</span>
      <button class="close" type="button" @click="message = null">×</button>
    </div>

    <section v-if="panel === 'form'" class="form-card card">
      <div class="form-grid">
        <label class="field">
          <span class="label">主机名称</span>
          <input v-model="form.name" class="input" placeholder="如 web-07" />
        </label>
        <label class="field">
          <span class="label">地址（IP）</span>
          <input v-model="form.address" class="input" placeholder="如 10.10.1.17" />
        </label>
        <label class="field">
          <span class="label">操作系统</span>
          <select v-model="form.os" class="select">
            <option value="linux">Linux</option>
            <option value="windows">Windows</option>
          </select>
        </label>
        <label class="field">
          <span class="label">分组</span>
          <input v-model="form.group" class="input" placeholder="如 Web 层" />
        </label>
      </div>

      <div class="probes">
        <span class="label">探测项</span>
        <div class="probe-row">
          <label class="check">
            <input v-model="form.icmp" type="checkbox" />
            ICMP 存活
          </label>
          <label class="check">
            <input v-model="form.tcp" type="checkbox" />
            TCP 端口
          </label>
          <input v-model.number="form.tcpPort" class="input port" type="number" min="1" max="65535" :disabled="!form.tcp" />
          <label class="check">
            <input v-model="form.http" type="checkbox" />
            HTTP 服务
          </label>
          <input v-model.number="form.httpPort" class="input port" type="number" min="1" max="65535" :disabled="!form.http" />
          <input v-model="form.httpPath" class="input path" placeholder="/" :disabled="!form.http" />
        </div>
      </div>

      <div class="form-actions">
        <button class="btn btn-sm" type="button" @click="panel = ''">取消</button>
        <button class="btn btn-primary btn-sm" type="button" :disabled="submitting" @click="submit">
          {{ submitting ? '保存中…' : '保存主机' }}
        </button>
      </div>
    </section>

    <section v-if="panel === 'bulk'" class="form-card card">
      <p class="panel-desc muted">
        每行一台主机，支持 <span class="mono">IP</span> 或 <span class="mono">IP,主机名,系统,分组</span>（逗号分隔，系统填
        linux / windows）。不填主机名时用 IP 作为名称。
      </p>
      <textarea
        v-model="bulkText"
        class="textarea mono"
        rows="7"
        placeholder="10.10.1.20,web-07,linux,Web 层&#10;10.10.8.20,win-fs-02,windows,文件服务器&#10;10.10.1.21"
      />
      <div class="panel-foot">
        <span class="faint">
          已解析 {{ bulkRows.length }} 台
          <template v-if="bulkErrorRows.length"> · {{ bulkErrorRows.length }} 行格式异常</template>
        </span>
        <div class="row gap-2">
          <button class="btn btn-sm" type="button" @click="panel = ''">取消</button>
          <button class="btn btn-primary btn-sm" type="button" :disabled="bulkSaving" @click="submitBulk">
            {{ bulkSaving ? '导入中…' : '开始导入' }}
          </button>
        </div>
      </div>
      <div v-if="bulkResult" class="bulk-result">
        <p v-if="bulkResult.created.length" class="ok">新增 {{ bulkResult.created.length }} 台：{{ bulkResult.created.join('、') }}</p>
        <p v-if="bulkResult.skipped.length" class="warn">
          跳过 {{ bulkResult.skipped.length }} 台：{{ bulkResult.skipped.map((s) => `${s.name}（${s.reason}）`).join('、') }}
        </p>
        <p v-if="bulkResult.errors.length" class="err">
          异常 {{ bulkResult.errors.length }} 条：{{ bulkResult.errors.map((e) => `${e.name || e.address}（${e.reason}）`).join('、') }}
        </p>
      </div>
    </section>

    <section v-if="panel === 'discover'" class="form-card card">
      <p class="panel-desc muted">
        扫描内网网段中已开放 9100（Linux node_exporter）或 9182（Windows exporter）端口的机器。仅支持私有网段、/22 及以上范围。
      </p>
      <div class="row gap-2 scan-bar">
        <input v-model="discoverCidr" class="input scan-input mono" placeholder="10.10.1.0/24" />
        <button class="btn btn-primary btn-sm" type="button" :disabled="scanning" @click="scan">
          {{ scanning ? '扫描中…' : '开始扫描' }}
        </button>
      </div>
      <div v-if="scanResult" class="scan-body">
        <p class="faint">
          扫描 {{ scanResult.scanned }} 个地址，发现 {{ scanResult.found.length }} 台，耗时 {{ scanResult.elapsed }} 秒
        </p>
        <div v-if="scanResult.found.length" class="table-card scan-table">
          <table>
            <thead>
              <tr>
                <th>选择</th>
                <th>地址</th>
                <th>开放端口</th>
                <th>系统判断</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in scanResult.found" :key="row.address">
                <td><input v-model="selected" type="checkbox" :value="row.address" /></td>
                <td class="mono">{{ row.address }}</td>
                <td class="mono">{{ row.ports.join(' / ') }}</td>
                <td>
                  <span class="tag">{{ row.os_guess === 'windows' ? 'Windows' : row.os_guess === 'linux' ? 'Linux' : '未知' }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="panel-foot">
          <span class="faint">已选 {{ selected.length }} 台</span>
          <button class="btn btn-primary btn-sm" type="button" :disabled="!selected.length" @click="addSelected">
            添加选中主机
          </button>
        </div>
      </div>
    </section>

    <div v-if="error" class="error-card card">
      <div>
        <b>主机列表加载失败</b>
        <p class="muted">{{ error }}</p>
      </div>
      <button class="btn btn-sm" type="button" @click="load">重试</button>
    </div>

    <div v-if="hosts.length" class="table-card card">
      <table>
        <thead>
          <tr>
            <th>主机名称</th>
            <th>地址</th>
            <th>系统</th>
            <th>分组</th>
            <th>探测项</th>
            <th class="right">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="host in hosts" :key="host.id || host.name">
            <td class="strong">{{ host.name }}</td>
            <td class="mono addr">{{ host.address }}</td>
            <td><span class="tag">{{ host.os === 'windows' ? 'Windows' : 'Linux' }}</span></td>
            <td class="muted">{{ host.group }}</td>
            <td>
              <div class="probe-tags">
                <span v-for="probe in host.probes || []" :key="probe.type + (probe.port || '')" class="tag">
                  {{ probeText(probe) }}
                </span>
              </div>
            </td>
            <td class="right">
              <template v-if="can('operator')">
                <template v-if="confirmId === (host.id || host.name)">
                  <button class="btn btn-danger btn-sm" type="button" @click="removeHost(host)">确认删除</button>
                  <button class="btn btn-sm" type="button" @click="confirmId = ''">取消</button>
                </template>
                <button v-else class="btn btn-sm" type="button" @click="confirmId = host.id || host.name">删除</button>
              </template>
              <span v-else class="faint">—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-else class="card">
      <EmptyState :title="loading ? '正在加载主机…' : '还没有配置主机'" desc="点击右上角「添加主机」录入服务器地址。" />
    </div>

    <section class="hint card">
      <div class="hint-head">
        <span class="section-title">采集器部署</span>
        <StatusPill v-if="store.mock" status="warn" text="当前为演示数据" />
      </div>
      <p class="muted">
        新增主机前，请先在目标服务器安装采集器：Linux 使用 node_exporter（端口 9100），Windows 使用
        windows_exporter（端口 9182）。脚本位于 <span class="mono">deploy/agent</span>。
      </p>
      <pre class="code mono"># Linux（目标机执行）
sudo bash deploy/agent/install-linux.sh

# Windows（管理员 PowerShell）
powershell -ExecutionPolicy Bypass -File deploy\agent\install-windows.ps1</pre>
    </section>
  </main>
</template>

<style scoped>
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

.form-card {
  padding: var(--sp-5);
  margin-bottom: var(--sp-4);
}

.head-actions {
  flex-wrap: wrap;
}

.panel-desc {
  font-size: var(--fs-sm);
  line-height: 1.7;
  margin-bottom: var(--sp-3);
}

.textarea {
  width: 100%;
  padding: var(--sp-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--surface);
  font-size: var(--fs-md);
  line-height: 1.7;
  resize: vertical;
  outline: none;
  transition: border-color 0.16s var(--ease), box-shadow 0.16s var(--ease);
}

.textarea:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(0, 113, 227, 0.12);
}

.panel-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  margin-top: var(--sp-3);
  font-size: var(--fs-sm);
  flex-wrap: wrap;
}

.bulk-result {
  margin-top: var(--sp-3);
  padding-top: var(--sp-3);
  border-top: 1px solid var(--border);
  font-size: var(--fs-sm);
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
}

.bulk-result .ok {
  color: #1a8f3a;
}

.bulk-result .warn {
  color: #a86a00;
}

.bulk-result .err {
  color: #c9241b;
}

.scan-bar {
  flex-wrap: wrap;
}

.scan-input {
  width: 220px;
}

.scan-body {
  margin-top: var(--sp-4);
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  font-size: var(--fs-sm);
}

.scan-table {
  border: 1px solid var(--border);
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--sp-4);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.label {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.probes {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  margin-top: var(--sp-4);
}

.probe-row {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-md);
  cursor: pointer;
  white-space: nowrap;
}

.check input {
  accent-color: var(--accent);
  width: 14px;
  height: 14px;
}

.port {
  width: 88px;
}

.path {
  width: 120px;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--sp-2);
  margin-top: var(--sp-5);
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

td.right {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--sp-2);
  border-bottom: 1px solid var(--border);
}

tbody tr:last-child td.right {
  border-bottom: none;
}

.strong {
  font-weight: 500;
}

.addr {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.probe-tags {
  display: flex;
  gap: var(--sp-1);
  flex-wrap: wrap;
}

.hint {
  margin-top: var(--sp-6);
  padding: var(--sp-4) var(--sp-5);
}

.hint-head {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  margin-bottom: var(--sp-2);
}

.hint p {
  font-size: var(--fs-sm);
  line-height: 1.7;
}

.code {
  margin: var(--sp-3) 0 0;
  padding: var(--sp-3) var(--sp-4);
  background: var(--surface-3);
  border-radius: var(--radius-sm);
  font-size: var(--fs-sm);
  color: var(--text-2);
  overflow-x: auto;
  white-space: pre;
}

@media (max-width: 900px) {
  .form-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .table-card {
    overflow-x: auto;
  }
  table {
    min-width: 720px;
  }
}

@media (max-width: 560px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
