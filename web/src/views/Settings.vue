<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { get, post, put, del } from '../api'
import { session } from '../session'
import SegmentedControl from '../components/SegmentedControl.vue'
import StatusPill from '../components/StatusPill.vue'
import EmptyState from '../components/EmptyState.vue'
import { fmtDateTime } from '../utils/format'

const tab = ref('rules')
const tabs = [
  { value: 'rules', label: '告警规则' },
  { value: 'notify', label: '通知推送' },
  { value: 'users', label: '用户权限' },
  { value: 'audit', label: '审计日志' }
]

const message = ref(null)
function flash(type, text) {
  message.value = { type, text }
}

// ---------------------------------------------------------------- 告警规则
const rules = reactive({ cpu_percent: 85, mem_percent: 90, disk_percent: 90, probe_fail_seconds: 120, latency_ms: 2000 })
const rulesFile = ref('')
const rulesSaving = ref(false)
const rulesLoaded = ref(false)

async function loadRules() {
  try {
    const data = await get('/api/alert-rules')
    Object.assign(rules, data.config || {})
    rulesFile.value = data.file || ''
    rulesLoaded.value = true
  } catch (err) {
    flash('error', err.message)
  }
}

async function saveRules() {
  rulesSaving.value = true
  message.value = null
  try {
    const data = await put('/api/alert-rules', { ...rules })
    if (data.reloaded) {
      flash('ok', '规则已保存并热加载到 Prometheus')
    } else {
      flash('warn', `规则已写入 ${data.file}，但热加载未成功：${data.reload_error || 'Prometheus 不可达'}`)
    }
  } catch (err) {
    flash('error', err.message)
  } finally {
    rulesSaving.value = false
  }
}

// ---------------------------------------------------------------- 通知推送
const notify = reactive({
  enabled: false,
  webhook_url: '',
  min_severity: 'warning',
  include_recovered: true,
  email: { enabled: false, host: '', port: 465, user: '', password: '', sender: '', receivers: '', has_password: false }
})
const notifySaving = ref(false)
const testing = ref(false)
const testResult = ref(null)

async function loadNotify() {
  try {
    const data = await get('/api/notify-settings')
    const cfg = data.config || {}
    Object.assign(notify, { ...cfg, email: { ...notify.email, ...(cfg.email || {}) } })
  } catch (err) {
    flash('error', err.message)
  }
}

function notifyPayload() {
  return {
    enabled: notify.enabled,
    webhook_url: notify.webhook_url.trim(),
    min_severity: notify.min_severity,
    include_recovered: notify.include_recovered,
    email: { ...notify.email }
  }
}

async function saveNotify() {
  notifySaving.value = true
  message.value = null
  try {
    const data = await put('/api/notify-settings', notifyPayload())
    Object.assign(notify.email, { ...notify.email, ...(data.config?.email || {}) })
    flash('ok', '通知配置已保存')
  } catch (err) {
    flash('error', err.message)
  } finally {
    notifySaving.value = false
  }
}

async function testNotify() {
  testing.value = true
  testResult.value = null
  message.value = null
  try {
    const data = await post('/api/notify-test', notifyPayload())
    testResult.value = data.result || {}
  } catch (err) {
    flash('error', err.message)
  } finally {
    testing.value = false
  }
}

// ---------------------------------------------------------------- 用户
const users = ref([])
const newUser = reactive({ username: '', password: '', role: 'viewer' })
const userSaving = ref(false)
const passwordTarget = ref('')
const passwordDraft = ref('')

async function loadUsers() {
  try {
    const data = await get('/api/users')
    users.value = data.users || []
  } catch (err) {
    flash('error', err.message)
  }
}

async function createUser() {
  message.value = null
  if (!newUser.username.trim() || newUser.password.length < 6) {
    flash('error', '用户名必填，密码至少 6 位')
    return
  }
  userSaving.value = true
  try {
    await post('/api/users', { username: newUser.username.trim(), password: newUser.password, role: newUser.role })
    flash('ok', `已创建用户 ${newUser.username}`)
    newUser.username = ''
    newUser.password = ''
    newUser.role = 'viewer'
    await loadUsers()
  } catch (err) {
    flash('error', err.message)
  } finally {
    userSaving.value = false
  }
}

async function changeRole(user, role) {
  if (role === user.role) return
  try {
    await put(`/api/users/${encodeURIComponent(user.username)}`, { role })
    flash('ok', `已把 ${user.username} 调整为 ${role}`)
    await loadUsers()
  } catch (err) {
    flash('error', err.message)
    await loadUsers()
  }
}

async function resetPassword(user) {
  if (passwordDraft.value.length < 6) {
    flash('error', '新密码至少 6 位')
    return
  }
  try {
    await put(`/api/users/${encodeURIComponent(user.username)}`, { password: passwordDraft.value })
    flash('ok', `已重置 ${user.username} 的密码`)
    passwordTarget.value = ''
    passwordDraft.value = ''
  } catch (err) {
    flash('error', err.message)
  }
}

async function removeUser(user) {
  try {
    await del(`/api/users/${encodeURIComponent(user.username)}`)
    flash('ok', `已删除用户 ${user.username}`)
    await loadUsers()
  } catch (err) {
    flash('error', err.message)
  }
}

// ---------------------------------------------------------------- 审计
const audit = ref([])

async function loadAudit() {
  try {
    const data = await get('/api/audit?limit=200')
    audit.value = data.items || []
  } catch (err) {
    flash('error', err.message)
  }
}

const actionLabel = {
  login: '登录',
  logout: '退出',
  'host.create': '新增主机',
  'host.bulk': '批量导入',
  'host.delete': '删除主机',
  'silence.create': '新增静默',
  'silence.delete': '解除静默',
  'rules.update': '修改告警规则',
  'notify.update': '修改通知配置',
  'notify.test': '测试通知',
  'user.create': '新增用户',
  'user.update': '修改用户',
  'user.delete': '删除用户'
}

watch(tab, (value) => {
  message.value = null
  testResult.value = null
  if (value === 'rules') loadRules()
  if (value === 'notify') loadNotify()
  if (value === 'users') loadUsers()
  if (value === 'audit') loadAudit()
})

onMounted(loadRules)
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">设置</h1>
        <p class="page-desc">告警阈值、通知通道、账号权限与操作审计</p>
      </div>
      <span class="tag">{{ session.user?.username }} · {{ session.user?.role_label }}</span>
    </div>

    <div class="section-head">
      <SegmentedControl v-model="tab" :options="tabs" />
    </div>

    <div v-if="message" class="message card" :class="message.type">
      <span>{{ message.text }}</span>
      <button class="close" type="button" @click="message = null">×</button>
    </div>

    <!-- 告警规则 -->
    <section v-if="tab === 'rules'" class="card panel">
      <div class="panel-head">
        <div>
          <div class="panel-title">告警阈值</div>
          <p class="panel-desc muted">保存后自动生成 Prometheus 规则文件，并尝试热加载；未连接 Prometheus 时下次启动生效。</p>
        </div>
        <button class="btn btn-primary btn-sm" type="button" :disabled="rulesSaving || !rulesLoaded" @click="saveRules">
          {{ rulesSaving ? '保存中…' : '保存并应用' }}
        </button>
      </div>

      <div class="rule-grid">
        <label class="field">
          <span class="label">CPU 使用率告警阈值（%）</span>
          <input v-model.number="rules.cpu_percent" class="input" type="number" min="1" max="100" />
        </label>
        <label class="field">
          <span class="label">内存使用率告警阈值（%）</span>
          <input v-model.number="rules.mem_percent" class="input" type="number" min="1" max="100" />
        </label>
        <label class="field">
          <span class="label">磁盘使用率告警阈值（%）</span>
          <input v-model.number="rules.disk_percent" class="input" type="number" min="1" max="100" />
        </label>
        <label class="field">
          <span class="label">探测失败持续（秒）</span>
          <input v-model.number="rules.probe_fail_seconds" class="input" type="number" min="10" max="3600" />
        </label>
        <label class="field">
          <span class="label">探测延迟告警阈值（毫秒）</span>
          <input v-model.number="rules.latency_ms" class="input" type="number" min="50" max="60000" />
        </label>
      </div>

      <p class="file-hint faint mono">规则文件：{{ rulesFile || 'deploy/prometheus/alerts.yml' }}</p>
    </section>

    <!-- 通知推送 -->
    <template v-if="tab === 'notify'">
      <section class="card panel">
        <div class="panel-head">
          <div>
            <div class="panel-title">推送开关</div>
            <p class="panel-desc muted">告警产生与恢复时推送到自定义机器人（飞书 / 钉钉 / 企业微信 / 通用 Webhook）。</p>
          </div>
        </div>
        <div class="switch-row">
          <label class="check">
            <input v-model="notify.enabled" type="checkbox" />
            启用告警通知
          </label>
          <label class="check">
            <input v-model="notify.include_recovered" type="checkbox" />
            恢复时也通知
          </label>
          <label class="field inline">
            <span class="label">最低推送级别</span>
            <select v-model="notify.min_severity" class="select">
              <option value="critical">仅严重</option>
              <option value="warning">警告及以上</option>
              <option value="info">全部</option>
            </select>
          </label>
        </div>
        <label class="field">
          <span class="label">Webhook 地址</span>
          <input v-model="notify.webhook_url" class="input" placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..." />
        </label>
      </section>

      <section class="card panel">
        <div class="panel-title">邮件通知（可选）</div>
        <div class="rule-grid">
          <label class="check wide">
            <input v-model="notify.email.enabled" type="checkbox" />
            启用邮件通道
          </label>
          <label class="field">
            <span class="label">SMTP 服务器</span>
            <input v-model="notify.email.host" class="input" placeholder="smtp.example.com" />
          </label>
          <label class="field">
            <span class="label">端口</span>
            <input v-model.number="notify.email.port" class="input" type="number" min="1" max="65535" />
          </label>
          <label class="field">
            <span class="label">账号</span>
            <input v-model="notify.email.user" class="input" placeholder="alert@example.com" />
          </label>
          <label class="field">
            <span class="label">密码 / 授权码</span>
            <input v-model="notify.email.password" class="input" type="password" :placeholder="notify.email.has_password ? '已保存，留空表示不修改' : 'SMTP 授权码'" />
          </label>
          <label class="field">
            <span class="label">发件人</span>
            <input v-model="notify.email.sender" class="input" placeholder="alert@example.com" />
          </label>
          <label class="field">
            <span class="label">收件人（逗号分隔）</span>
            <input v-model="notify.email.receivers" class="input" placeholder="ops@example.com" />
          </label>
        </div>
      </section>

      <div class="panel-actions">
        <button class="btn btn-sm" type="button" :disabled="testing" @click="testNotify">
          {{ testing ? '发送中…' : '发送测试通知' }}
        </button>
        <button class="btn btn-primary btn-sm" type="button" :disabled="notifySaving" @click="saveNotify">
          {{ notifySaving ? '保存中…' : '保存配置' }}
        </button>
      </div>

      <div v-if="testResult" class="card panel result">
        <div class="panel-title">测试结果</div>
        <p v-if="testResult.skipped" class="muted">{{ testResult.skipped }}</p>
        <p v-for="(value, key) in testResult" v-show="typeof value === 'object'" :key="key" class="result-line">
          <span class="tag">{{ key }}</span>
          <StatusPill :status="value.ok ? 'ok' : 'danger'" :text="value.ok ? '发送成功' : `失败：${value.error}`" />
        </p>
      </div>
    </template>

    <!-- 用户 -->
    <template v-if="tab === 'users'">
      <section class="card panel">
        <div class="panel-title">新增用户</div>
        <div class="user-form">
          <input v-model="newUser.username" class="input" placeholder="用户名" />
          <input v-model="newUser.password" class="input" type="password" placeholder="密码（至少 6 位）" />
          <select v-model="newUser.role" class="select">
            <option value="viewer">只读</option>
            <option value="operator">运维</option>
            <option value="admin">管理员</option>
          </select>
          <button class="btn btn-primary btn-sm" type="button" :disabled="userSaving" @click="createUser">添加</button>
        </div>
      </section>

      <div v-if="users.length" class="table-card card">
        <table>
          <thead>
            <tr>
              <th>用户名</th>
              <th>角色</th>
              <th>创建时间</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="user in users" :key="user.username">
              <td class="strong">{{ user.username }}</td>
              <td>
                <select class="select role-select" :value="user.role" @change="changeRole(user, $event.target.value)">
                  <option value="viewer">只读</option>
                  <option value="operator">运维</option>
                  <option value="admin">管理员</option>
                </select>
              </td>
              <td class="muted mono">{{ fmtDateTime(user.created) }}</td>
              <td class="right actions">
                <template v-if="passwordTarget === user.username">
                  <input v-model="passwordDraft" class="input pwd" type="password" placeholder="新密码" />
                  <button class="btn btn-sm" type="button" @click="resetPassword(user)">确认</button>
                  <button class="btn btn-sm" type="button" @click="passwordTarget = ''; passwordDraft = ''">取消</button>
                </template>
                <template v-else>
                  <button class="btn btn-sm" type="button" @click="passwordTarget = user.username; passwordDraft = ''">重置密码</button>
                  <button
                    v-if="user.username !== session.user?.username"
                    class="btn btn-sm btn-danger"
                    type="button"
                    @click="removeUser(user)"
                  >
                    删除
                  </button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card">
        <EmptyState title="没有用户" desc="至少保留一个管理员账号。" />
      </div>
    </template>

    <!-- 审计 -->
    <template v-if="tab === 'audit'">
      <div class="row gap-2 audit-bar">
        <button class="btn btn-sm" type="button" @click="loadAudit">刷新</button>
        <span class="faint">最近 200 条写操作</span>
      </div>
      <div v-if="audit.length" class="table-card card">
        <table>
          <thead>
            <tr>
              <th>时间</th>
              <th>用户</th>
              <th>操作</th>
              <th>对象</th>
              <th>详情</th>
              <th>来源 IP</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in audit" :key="item.id">
              <td class="mono">{{ fmtDateTime(item.ts) }}</td>
              <td class="strong">{{ item.username || '—' }}</td>
              <td><span class="tag">{{ actionLabel[item.action] || item.action }}</span></td>
              <td class="mono">{{ item.target || '—' }}</td>
              <td class="muted">{{ item.detail || '—' }}</td>
              <td class="mono faint">{{ item.ip || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card">
        <EmptyState title="暂无审计记录" desc="新增主机、修改规则等操作会记录在这里。" />
      </div>
    </template>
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

.message.warn {
  background: var(--warn-soft);
  border-color: #ffe2b8;
  color: #a86a00;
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

.panel {
  padding: var(--sp-5);
  margin-bottom: var(--sp-3);
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--sp-4);
  margin-bottom: var(--sp-4);
  flex-wrap: wrap;
}

.panel-title {
  font-size: var(--fs-lg);
  font-weight: 600;
}

.panel-desc {
  margin-top: var(--sp-1);
  font-size: var(--fs-sm);
  line-height: 1.6;
}

.rule-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--sp-4);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.field.inline {
  flex-direction: row;
  align-items: center;
  gap: var(--sp-2);
}

.label {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.switch-row {
  display: flex;
  align-items: center;
  gap: var(--sp-5);
  flex-wrap: wrap;
  margin-bottom: var(--sp-4);
}

.check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-md);
  cursor: pointer;
}

.check.wide {
  grid-column: 1 / -1;
}

.check input {
  accent-color: var(--accent);
  width: 14px;
  height: 14px;
}

.file-hint {
  margin-top: var(--sp-4);
  font-size: var(--fs-xs);
}

.panel-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--sp-2);
  margin-bottom: var(--sp-3);
}

.result {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.result-line {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-sm);
}

.user-form {
  display: flex;
  gap: var(--sp-2);
  margin-top: var(--sp-3);
  flex-wrap: wrap;
}

.user-form .input,
.user-form .select {
  width: 180px;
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

.actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--sp-2);
}

.role-select {
  height: var(--ctl-h-sm);
  font-size: var(--fs-sm);
}

.pwd {
  width: 140px;
  height: var(--ctl-h-sm);
}

.audit-bar {
  margin-bottom: var(--sp-3);
  font-size: var(--fs-sm);
}

@media (max-width: 900px) {
  .rule-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .table-card {
    overflow-x: auto;
  }
  table {
    min-width: 640px;
  }
}

@media (max-width: 560px) {
  .rule-grid {
    grid-template-columns: 1fr;
  }
}
</style>
