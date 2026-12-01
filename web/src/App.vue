<script setup>
import { computed, onBeforeUnmount, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import TopNav from './components/TopNav.vue'
import { startPolling, stopPolling } from './store'
import { session } from './session'

const route = useRoute()
const router = useRouter()

const showNav = computed(() => !route.meta.public && !route.meta.bare)

function managePolling() {
  if (route.meta.public || !session.user) {
    stopPolling()
    return
  }
  startPolling(3000)
}

function onUnauthorized() {
  if (route.meta.public) return
  router.push({ path: '/login', query: { redirect: route.fullPath } })
}

onMounted(() => {
  window.addEventListener('cv:unauthorized', onUnauthorized)
  managePolling()
})

onBeforeUnmount(() => {
  window.removeEventListener('cv:unauthorized', onUnauthorized)
  stopPolling()
})

watch(() => route.fullPath, managePolling)
watch(() => session.user, managePolling)
</script>

<template>
  <TopNav v-if="showNav" />
  <RouterView v-slot="{ Component }">
    <Transition name="fade" mode="out-in">
      <component :is="Component" />
    </Transition>
  </RouterView>
</template>
