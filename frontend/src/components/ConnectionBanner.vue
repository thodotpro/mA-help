<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

// Visibility of system status (ISO 9241-110, Selbstbeschreibungsfähigkeit).
const online = ref(navigator.onLine)
const update = () => (online.value = navigator.onLine)
onMounted(() => {
  window.addEventListener('online', update)
  window.addEventListener('offline', update)
})
onBeforeUnmount(() => {
  window.removeEventListener('online', update)
  window.removeEventListener('offline', update)
})
</script>

<template>
  <p
    v-if="!online"
    class="pt-safe bg-danger-tint px-4 py-2 text-center text-sm font-bold text-danger"
    role="status"
  >
    No connection. Nothing is lost: you can send again once you are back online.
  </p>
</template>
