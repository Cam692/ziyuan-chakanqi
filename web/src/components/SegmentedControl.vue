<script setup>
defineProps({
  modelValue: { type: [String, Number], required: true },
  options: { type: Array, required: true } // [{ value, label }]
})
defineEmits(['update:modelValue'])
</script>

<template>
  <div class="segmented">
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      class="seg"
      :class="{ active: modelValue === option.value }"
      @click="$emit('update:modelValue', option.value)"
    >
      {{ option.label }}
    </button>
  </div>
</template>

<style scoped>
.segmented {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  height: var(--ctl-h);
  background: var(--surface-3);
  border-radius: var(--radius-sm);
}

.seg {
  height: 100%;
  padding: 0 var(--sp-3);
  border-radius: 6px;
  font-size: var(--fs-sm);
  color: var(--text-2);
  transition: background 0.16s var(--ease), color 0.16s var(--ease), box-shadow 0.16s var(--ease);
}

.seg:hover {
  color: var(--text);
}

.seg.active {
  background: var(--surface);
  color: var(--text);
  font-weight: 500;
  box-shadow: var(--shadow-sm);
}
</style>
