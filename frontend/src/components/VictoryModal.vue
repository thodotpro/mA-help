<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Hero } from '@/api'
import { playChime } from '@/sound'

const props = defineProps<{ points: number; heroes: Hero[]; heroId: string }>()
defineEmits<{ close: [] }>()

const shown = ref(0)
let frame = 0

const leaderboard = computed(() =>
  [...props.heroes].sort((a, b) => b.total_points - a.total_points),
)

onMounted(() => {
  playChime()
  const duration = 1200
  const start = performance.now()
  const step = (now: number) => {
    const progress = Math.min(1, (now - start) / duration)
    shown.value = Math.round(props.points * (1 - (1 - progress) ** 3))
    if (progress < 1) frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
})
onBeforeUnmount(() => cancelAnimationFrame(frame))
</script>

<template>
  <div class="fixed inset-0 z-20 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-label="Quest complete">
    <div class="w-full max-w-sm animate-[pop_0.35s_ease-out] rounded-2xl border border-amber-400 bg-slate-900 p-5 text-center shadow-2xl">
      <p class="text-4xl" aria-hidden="true">🏆</p>
      <h2 class="mt-1 text-lg font-bold text-amber-300">Quest complete!</h2>
      <p class="mt-2 text-4xl font-extrabold text-amber-400" aria-live="polite">+{{ shown }}</p>
      <p class="text-xs uppercase tracking-wide text-slate-400">Bonuspunkte</p>

      <ol class="mt-4 space-y-1 text-left text-sm">
        <li
          v-for="(hero, index) in leaderboard"
          :key="hero.id"
          class="flex items-center justify-between rounded-md px-3 py-1"
          :class="hero.id === heroId ? 'bg-amber-400 font-bold text-slate-900' : 'bg-slate-800'"
        >
          <span>{{ index + 1 }}. {{ hero.display_name }}</span>
          <span>{{ hero.total_points }}</span>
        </li>
      </ol>

      <button class="mt-5 w-full rounded-md bg-emerald-600 py-3 text-sm font-bold text-white" @click="$emit('close')">
        Back to the quest board
      </button>
    </div>
  </div>
</template>

<style>
@keyframes pop {
  from { transform: scale(0.8); opacity: 0; }
  to { transform: scale(1); opacity: 1; }
}
</style>
