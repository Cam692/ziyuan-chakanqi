<script setup>
import { computed, ref } from 'vue'
import HostCard from '../components/HostCard.vue'
import EmptyState from '../components/EmptyState.vue'
import StatusPill from '../components/StatusPill.vue'
import { store, refreshOverview } from '../store'
import { fmtPercent } from '../utils/format'

const keyword = ref('')
const group = ref('all')

const groups = computed(() => Array.from(new Set(store.hosts.map((h) => h.group))))
const hosts = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return store.hosts.filter((h) => {
    const hitGroup = group.value === 'all' || h.group === group.value
    const hitKw = !kw || `${h.name} ${h.instance} ${h.group}`.toLowerCase().includes(kw)
    return hitGroup && hitKw
  })
})
const alertTotal = computed(() => store.summary.critical + store.summary.warning)

function focusGroup(name) {
  group.value = name
}
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">总览</h1>
        <p class="page-desc">所有服务器资源与运行状态，每 3 秒自动刷新</p>
      </div>
      <div class="row gap-2">
        <RouterLink to="/wall" class="btn btn-sm">监控大屏</RouterLink>
        <button class="btn btn-sm" type="button" @click="refreshOverview">立即刷新</button>
      </div>
    </div>

    <div v-if="store.error" class="error-card card">
      <div>
        <b>无法连接后端服务</b>
        <p class="muted">{{ store.error }}</p>
        <p class="faint hint">请确认后端已启动（uvicorn main:app），或 Prometheus 地址配置正确。</p>
      </div>
      <button class="btn btn-sm" type="button" @click="refreshOverview">重试</button>
    </div>

    <section class="summary card">
      <div class="cell">
        <span class="k">在线主机</span>
        <span class="v num">{{ store.summary.online }}<em>/ {{ store.summary.total }}</em></span>
        <span class="s" :class="{ bad: store.summary.offline > 0 }">
          {{ store.summary.offline > 0 ? `${store.summary.offline} 台离线` : '全部在线' }}
        </span>
      </div>
      <div class="cell">
        <span class="k">平均 CPU</span>
        <span class="v num">{{ fmtPercent(store.summary.avg_cpu) }}</span>
        <span class="s">全集群在线主机</span>
      </div>
      <div class="cell">
        <span class="k">平均内存</span>
        <span class="v num">{{ fmtPercent(store.summary.avg_mem) }}</span>
        <span class="s">全集群在线主机</span>
      </div>
      <RouterLink to="/alerts" class="cell link">
        <span class="k">活跃告警</span>
        <span class="v num" :class="{ bad: alertTotal > 0 }">{{ alertTotal }}</span>
        <span class="s">
          严重 {{ store.summary.critical }} · 警告 {{ store.summary.warning }}
        </span>
      </RouterLink>
    </section>

    <div v-if="store.groups.length" class="section-head">
      <div class="section-title">
        分组健康度
        <span class="section-count">{{ store.groups.length }} 个分组</span>
      </div>
    </div>

    <div v-if="store.groups.length" class="group-grid">
      <button
        v-for="item in store.groups"
        :key="item.name"
        class="group-card card"
        type="button"
        @click="focusGroup(item.name)"
      >
        <div class="group-head">
          <span class="group-name">{{ item.name }}</span>
          <StatusPill :status="item.level" :text="`健康 ${item.health}`" />
        </div>
        <div class="health-bar">
          <i :class="item.level" :style="{ width: `${item.health}%` }" />
        </div>
        <div class="group-meta">
          <span>{{ item.online }}/{{ item.total }} 在线</span>
          <span>CPU {{ item.avg_cpu }}% · 内存 {{ item.avg_mem }}%</span>
        </div>
      </button>
    </div>

    <div class="section-head">
      <div class="section-title">
        主机状态
        <span class="section-count">{{ hosts.length }} 台</span>
      </div>
      <div class="row gap-2 toolbar">
        <input v-model="keyword" class="input search" placeholder="搜索主机 / IP" />
        <select v-model="group" class="select">
          <option value="all">全部分组</option>
          <option v-for="g in groups" :key="g" :value="g">{{ g }}</option>
        </select>
      </div>
    </div>

    <div v-if="hosts.length" class="host-grid">
      <HostCard v-for="host in hosts" :key="host.instance" :host="host" />
    </div>
    <div v-else class="card">
      <EmptyState
        :title="store.loading ? '正在加载主机数据…' : '没有匹配的主机'"
        :desc="store.loading ? '' : '可在「主机管理」中添加服务器，或调整筛选条件。'"
      />
    </div>
  </main>
</template>

<style scoped>
.error-card {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--sp-4);
  padding: var(--sp-4);
  margin-bottom: var(--sp-4);
  background: var(--danger-soft);
  border-color: #ffd7d4;
}

.error-card b {
  font-size: var(--fs-md);
  color: #c9241b;
}

.error-card p {
  margin-top: 2px;
  font-size: var(--fs-sm);
}

.hint {
  margin-top: var(--sp-1);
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
  transition: background 0.16s var(--ease);
}

.cell:first-child {
  border-left: none;
}

.cell.link:hover {
  background: var(--surface-2);
}

.k {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.v {
  font-size: var(--fs-3xl);
  font-weight: 600;
  letter-spacing: -0.03em;
  line-height: 1.2;
}

.v em {
  font-size: var(--fs-lg);
  font-weight: 400;
  font-style: normal;
  color: var(--text-3);
  margin-left: 2px;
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

.toolbar {
  flex-wrap: wrap;
}

.search {
  width: 190px;
}

.host-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(256px, 1fr));
  gap: var(--sp-3);
}

.group-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--sp-3);
}

.group-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-4);
  text-align: left;
  transition: border-color 0.16s var(--ease), box-shadow 0.16s var(--ease);
}

.group-card:hover {
  border-color: var(--border-strong);
  box-shadow: var(--shadow);
}

.group-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.group-name {
  font-size: var(--fs-md);
  font-weight: 600;
}

.health-bar {
  height: 5px;
  border-radius: var(--radius-pill);
  background: var(--surface-3);
  overflow: hidden;
}

.health-bar i {
  display: block;
  height: 100%;
  border-radius: var(--radius-pill);
  transition: width 0.4s var(--ease);
}

.health-bar i.ok {
  background: var(--ok);
}

.health-bar i.warn {
  background: var(--warn);
}

.health-bar i.danger {
  background: var(--danger);
}

.group-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--fs-xs);
  color: var(--text-3);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 900px) {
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

@media (max-width: 560px) {
  .summary {
    grid-template-columns: 1fr;
  }
  .cell {
    border-left: none;
    border-top: 1px solid var(--border);
  }
  .cell:first-child {
    border-top: none;
  }
  .v {
    font-size: var(--fs-2xl);
  }
  .search {
    flex: 1;
    width: auto;
    min-width: 0;
  }
}
</style>
