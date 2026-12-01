<script setup>
import { computed } from 'vue'
import { levelColor } from '../utils/format'

const props = defineProps({
  value: { type: Number, default: null },
  label: { type: String, default: '' },
  size: { type: Number, default: 54 }
})

const stroke = 5
const radius = computed(() => (props.size - stroke) / 2)
const circumference = computed(() => 2 * Math.PI * radius.value)
const ratio = computed(() => {
  if (props.value === null || props.value === undefined) return 0
  return Math.min(100, Math.max(0, props.value)) / 100
})
const dashOffset = computed(() => circumference.value * (1 - ratio.value))
const color = computed(() => levelColor(props.value))
const display = computed(() =>
  props.value === null || props.value === undefined ? '—' : Math.round(props.value)
)
</script>

<template>
  <div class="gauge" :style="{ width: size + 'px' }">
    <svg :width="size" :height="size" :viewBox="`0 0 ${size} ${size}`">
      <circle
        :cx="size / 2"
        :cy="size / 2"
        :r="radius"
        fill="none"
        stroke="var(--surface-3)"
        :stroke-width="stroke"
      />
      <circle
        :cx="size / 2"
        :cy="size / 2"
        :r="radius"
        fill="none"
        :stroke="color"
        :stroke-width="stroke"
        stroke-linecap="round"
        :stroke-dasharray="circumference"
        :stroke-dashoffset="dashOffset"
        :transform="`rotate(-90 ${size / 2} ${size / 2})`"
        class="ring"
      />
    </svg>
    <span class="value mono" :style="{ color }">{{ display }}</span>
    <span class="label">{{ label }}</span>
  </div>
</template>

<style scoped>
.gauge {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
}

svg {
  display: block;
}

.ring {
  transition: stroke-dashoffset 0.6s var(--ease), stroke 0.3s var(--ease);
}

.value {
  position: absolute;
  top: 18px;
  font-size: var(--fs-sm);
  font-weight: 600;
  letter-spacing: -0.02em;
}

.label {
  margin-top: 2px;
  font-size: var(--fs-xs);
  color: var(--text-3);
}
</style>
