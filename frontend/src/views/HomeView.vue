<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import AppHeader from '@/components/AppHeader.vue'
import QuestCard from '@/components/QuestCard.vue'
import { useAuthStore } from '@/stores/auth'
import { useBoardStore } from '@/stores/board'

const board = useBoardStore()
const auth = useAuthStore()

/** Quests already started come first, then the most valuable (= most urgent) one. */
const open = computed(() => {
  const started = (status: string) => (status === 'WAITING_FOR_HERO' ? 0 : 1)
  return board.quests
    .filter((q) => q.status !== 'RESOLVED')
    .sort((a, b) => started(b.status) - started(a.status) || b.bounty_points - a.bounty_points)
})
const done = computed(() => board.quests.filter((q) => q.status === 'RESOLVED'))

onMounted(() => void board.start())
onBeforeUnmount(() => board.stop())
</script>

<template>
  <AppHeader :points="board.totalPoints" />
  <main class="mx-auto max-w-md space-y-5 p-4 pb-28">
    <p v-if="board.offline" class="rounded-xl bg-danger-tint px-4 py-3 text-sm text-danger" role="status">
      No connection to the mAIhelp server. Trying again automatically.
    </p>

    <section v-if="open[0]">
      <h2 class="mb-2 text-sm font-bold text-muted">Next quest</h2>
      <QuestCard :key="open[0].id" :quest="open[0]" featured />
    </section>
    <div v-else-if="!board.offline" class="card px-6 py-10 text-center">
      <p class="text-lg font-bold">All clear</p>
      <p v-if="!auth.user?.is_available" class="mt-1 text-sm text-muted">
        You are off duty, so no new quests are assigned to you. Switch back on in your profile.
      </p>
      <p v-else class="mt-1 text-sm text-muted">New quests appear here by themselves, with a short sound.</p>
    </div>

    <section v-if="open.length > 1">
      <h2 class="mb-2 text-sm font-bold text-muted">Also waiting ({{ open.length - 1 }})</h2>
      <ul class="card divide-y divide-line">
        <li v-for="quest in open.slice(1)" :key="quest.id"><QuestCard :quest="quest" /></li>
      </ul>
    </section>

    <details v-if="done.length">
      <summary class="cursor-pointer py-3 text-sm font-bold text-muted">Done ({{ done.length }})</summary>
      <ul class="card divide-y divide-line">
        <li v-for="quest in done" :key="quest.id"><QuestCard :quest="quest" /></li>
      </ul>
    </details>
  </main>
</template>
