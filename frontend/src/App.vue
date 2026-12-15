<script setup lang="ts">
import { watch } from 'vue'
import { RouterView } from 'vue-router'
import NotificationBanners from '@/components/NotificationBanners.vue'
import { useAuthStore } from '@/stores/auth'
import { useBoardStore } from '@/stores/board'
import ConnectionBanner from '@/components/ConnectionBanner.vue'

// One poll for the whole session, so a new quest is announced on every page.
const auth = useAuthStore()
const board = useBoardStore()
watch(
  () => auth.user?.id,
  (id) => (id ? void board.start() : board.stop()),
  { immediate: true },
)
</script>

<template>
  <div class="min-h-dvh bg-page font-sans text-ink antialiased">
    <ConnectionBanner />
    <NotificationBanners />
    <RouterView />
  </div>
</template>
