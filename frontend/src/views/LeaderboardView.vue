<script setup lang="ts">
import UserAvatar from '@/components/UserAvatar.vue'
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '@/components/AppHeader.vue'
import { fetchLeaderboard, type Leaderboard } from '@/api'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const board = ref<Leaderboard | null>(null)
const error = ref(false)

onMounted(async () => {
  try {
    board.value = await fetchLeaderboard()
  } catch {
    error.value = true
  }
})
</script>

<template>
  <AppHeader :wide="auth.isAdmin" />
  <main class="mx-auto max-w-md space-y-4 p-4 pb-28">
    <p v-if="error" class="rounded-xl bg-danger-tint px-4 py-3 text-sm text-danger" role="alert">Could not load the ranking.</p>
    <div v-else-if="board?.mode === 'off'" class="card px-6 py-10 text-center">
      <p class="text-lg font-bold">No ranking</p>
      <p class="mt-1 text-sm text-muted">Your company has switched the ranking off. Your points are still credited.</p>
    </div>
    <template v-else-if="board">
      <ol class="card divide-y divide-line">
        <li
          v-for="entry in board.entries"
          :key="entry.rank"
          class="flex items-center gap-3 px-4 py-3"
          :class="{ 'font-bold text-accent': entry.you }"
        >
          <span class="w-5 tabular-nums">{{ entry.rank }}</span>
          <UserAvatar :src="entry.avatar" :name="entry.name" size="sm" />
          <span class="flex-1">{{ entry.name }}<template v-if="entry.you"> (you)</template></span>
          <span class="tabular-nums">{{ entry.points }}</span>
        </li>
      </ol>
      <p v-if="board.mode === 'anonymous'" class="text-sm text-muted">Other colleagues are shown anonymously.</p>
    </template>
    <RouterLink v-if="auth.isAdmin" to="/admin" class="btn btn-secondary">Back to admin</RouterLink>
  </main>
</template>
