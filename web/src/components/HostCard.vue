<script setup>
import { useRouter } from 'vue-router'
import RingGauge from './RingGauge.vue'
import { fmtRate, fmtUptime } from '../utils/format'

const props = defineProps({
  host: { type: Object, required: true }
})

const router = useRouter()

function open() {
  router.push({ name: 'host', query: { instance: props.host.instance } })
}
</script>

<template>
  <button class="host" :class="{ offline: !host.online }" type="button" @click="open">
    <div class="top">
      <span class="dot" :class="host.online ? 'ok' : 'danger'" />
      <span class="name">{{ host.name }}</span>
      <span class="tag">{{ host.os === 'windows' ? 'Windows' : 'Linux' }}</span>
    </div>

    <div class="sub mono">{{ host.group }} · {{ host.instance }}</div>

    <div class="gauges">
      <RingGauge :value="host.cpu" label="CPU" />
      <RingGauge :value="host.mem" label="内存" />
      <RingGauge :value="host.disk" label="磁盘" />
    </div>

    <div class="foot">
      <span>↓ {{ fmtRate(host.rx) }}</span>
      <span>↑ {{ fmtRate(host.tx) }}</span>
      <span class="uptime">{{ host.online ? fmtUptime(host.uptime) : '离线' }}</span>
    </div>
  </button>
</template>

<style scoped>
.host {
  display: block;
  width: 100%;
  text-align: left;
  padding: var(--sp-4);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
  transition: box-shadow 0.18s var(--ease), border-color 0.18s var(--ease), transform 0.18s var(--ease);
}

.host:hover {
  border-color: var(--border-strong);
  box-shadow: var(--shadow);
  transform: translateY(-1px);
}

.host.offline {
  background: var(--surface-2);
}

.top {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.dot {
  width: 7px;
  height: 7px;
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

.name {
  font-size: var(--fs-lg);
  font-weight: 600;
  letter-spacing: -0.01em;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sub {
  margin-top: 2px;
  font-size: var(--fs-xs);
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gauges {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin: var(--sp-3) 0 var(--sp-2);
}

.foot {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  padding-top: var(--sp-2);
  border-top: 1px solid var(--border);
  font-size: var(--fs-xs);
  color: var(--text-2);
  font-variant-numeric: tabular-nums;
}

.uptime {
  margin-left: auto;
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
