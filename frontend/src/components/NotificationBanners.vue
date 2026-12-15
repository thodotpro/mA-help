<script setup lang="ts">
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import { useAuthStore } from '@/stores/auth'
import { useBoardStore } from '@/stores/board'

const board = useBoardStore()
const auth = useAuthStore()
const router = useRouter()

function open(alert: { id: string; questId: string }) {
  board.dismiss(alert.id)
  void router.push(auth.isAdmin ? { name: 'admin' } : { name: 'quest', params: { id: alert.questId } })
}
</script>

<template>
  <div class="pt-safe pointer-events-none fixed inset-x-0 top-0 z-40 mx-auto max-w-md space-y-2 px-3 pt-2" aria-live="polite">
    <div
      v-for="alert in board.alerts"
      :key="alert.id"
      class="card pointer-events-auto flex items-stretch overflow-hidden shadow-lg"
      :role="alert.urgent ? 'alert' : 'status'"
    >
      <span class="w-1.5 shrink-0" :class="alert.urgent ? 'bg-danger' : 'bg-accent'" />
      <button class="min-h-14 flex-1 px-3 py-2 text-left" @click="open(alert)">
        <span class="block text-sm font-bold">{{ alert.title }}</span>
        <span class="block text-sm text-muted">{{ alert.text }}</span>
      </button>
      <button class="min-h-12 min-w-12 text-muted" aria-label="Dismiss" @click="board.dismiss(alert.id)">
        <AppIcon name="close" class="mx-auto" />
      </button>
    </div>
  </div>
</template>
