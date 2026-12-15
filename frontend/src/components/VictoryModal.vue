<script setup lang="ts">
import UserAvatar from '@/components/UserAvatar.vue'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { fetchLeaderboard, type Leaderboard } from '@/api'
import { playChime } from '@/sound'

const props = defineProps<{ points: number }>()
defineEmits<{ close: [] }>()

const shown = ref(0)
let frame = 0

// Shown as far as the works agreement allows (off, anonymous or with names).
const leaderboard = ref<Leaderboard | null>(null)

onMounted(() => {
  fetchLeaderboard().then((l) => (leaderboard.value = l)).catch(() => {})
  playChime()
  const duration = 800
  const start = performance.now()
  const step = (now: number) => {
    const progress = Math.max(0, Math.min(1, (now - start) / duration))
    shown.value = Math.round(props.points * (1 - (1 - progress) ** 3))
    if (progress < 1) frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
})
onBeforeUnmount(() => cancelAnimationFrame(frame))
</script>

<template>
  <div class="fixed inset-0 z-20 flex items-end justify-center bg-black/50" role="dialog" aria-modal="true" aria-label="Quest complete">
    <div class="max-h-full w-full max-w-md overflow-y-auto rounded-t-2xl bg-page p-5 pb-safe">
      <div>
        <h2 class="text-lg font-bold">Quest complete</h2>
      </div>
      <p class="mt-3 text-4xl font-bold tabular-nums" aria-live="polite">+{{ shown }}</p>
      <p class="text-sm text-muted">Bonuspunkte</p>

      <template v-if="leaderboard && leaderboard.mode !== 'off'">
        <h3 class="mt-5 text-sm font-bold text-muted">Leaderboard</h3>
        <ol class="mt-1 divide-y divide-line border-y border-line">
          <li
            v-for="entry in leaderboard.entries"
            :key="entry.rank"
            class="flex items-center gap-3 py-2.5"
            :class="{ 'font-bold text-accent': entry.you }"
          >
            <span class="w-4 tabular-nums">{{ entry.rank }}</span>
            <UserAvatar :src="entry.avatar" :name="entry.name" size="sm" />
            <span class="flex-1">{{ entry.name }}<template v-if="entry.you"> (you)</template></span>
            <span class="tabular-nums">{{ entry.points }}</span>
          </li>
        </ol>
      </template>

      <button class="btn btn-primary mt-5" @click="$emit('close')">Back to quests</button>
    </div>
  </div>
</template>
