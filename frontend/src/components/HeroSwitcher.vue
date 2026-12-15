<script setup lang="ts">
import { computed } from 'vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { shortName } from '@/quest'
import { useBoardStore } from '@/stores/board'

const board = useBoardStore()
const active = computed(() => board.heroes.find((h) => h.id === board.heroId))
const options = computed(() => [
  { id: null, name: 'All' },
  ...board.heroes.map((h) => ({ id: h.id as string | null, name: shortName(h) })),
])
</script>

<template>
  <header class="sticky top-0 z-10 border-b border-line bg-surface pt-safe">
    <div class="mx-auto max-w-md px-4 pb-3">
      <div class="flex items-center justify-between gap-3 py-1">
        <h1 class="text-xl font-bold">m<span class="text-accent">AI</span>help</h1>
        <div class="flex items-center gap-1">
          <p v-if="board.totalPoints !== null" class="text-sm text-muted">
            <span class="font-bold text-ink tabular-nums">{{ board.totalPoints }}</span> Bonuspunkte
          </p>
          <ThemeToggle />
        </div>
      </div>
      <div class="flex gap-1 rounded-xl bg-page p-1" role="group" aria-label="Choose hero">
        <button
          v-for="option in options"
          :key="option.id ?? 'all'"
          class="min-h-12 flex-1 rounded-lg text-sm font-medium"
          :class="board.heroId === option.id ? 'border border-line bg-surface font-bold' : 'text-muted'"
          :aria-pressed="board.heroId === option.id"
          @click="board.switchHero(option.id)"
        >
          {{ option.name }}
        </button>
      </div>
      <p v-if="active" class="mt-2 text-sm text-muted">{{ active.rpg_class }}</p>
    </div>
  </header>
</template>
