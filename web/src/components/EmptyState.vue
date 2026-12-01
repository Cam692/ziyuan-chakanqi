<script setup>
defineProps({
  title: { type: String, default: '' },
  desc: { type: String, default: '' }
})
</script>

<template>
  <div class="empty">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
      <path d="M3 12h4l2 5 4-10 2 5h6" />
    </svg>
    <p class="title">{{ title || '暂无数据' }}</p>
    <p v-if="desc" class="desc">{{ desc }}</p>
  </div>
</template>

<style scoped>
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--sp-8) var(--sp-4);
  color: var(--text-3);
}

svg {
  width: 28px;
  height: 28px;
  margin-bottom: var(--sp-3);
}

.title {
  font-size: var(--fs-md);
  color: var(--text-2);
}

.desc {
  margin-top: var(--sp-1);
  font-size: var(--fs-sm);
  color: var(--text-3);
  text-align: center;
}
</style>
