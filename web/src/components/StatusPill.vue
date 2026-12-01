<script setup>
const props = defineProps({
  status: { type: String, default: 'muted' }, // ok | warn | danger | muted
  text: { type: String, required: true }
})
</script>

<template>
  <span class="pill" :class="status">
    <i class="dot" />
    {{ text }}
  </span>
</template>

<style scoped>
.pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 20px;
  padding: 0 var(--sp-2);
  border-radius: var(--radius-sm);
  font-size: var(--fs-xs);
  font-weight: 500;
  white-space: nowrap;
}

.dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
}

.ok {
  color: #1a8f3a;
  background: var(--ok-soft);
}

.warn {
  color: #a86a00;
  background: var(--warn-soft);
}

.danger {
  color: #c9241b;
  background: var(--danger-soft);
}

.muted {
  color: var(--text-2);
  background: var(--surface-3);
}
</style>
