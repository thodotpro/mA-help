<script setup lang="ts">
import { computed } from 'vue'
import { useBoardStore } from '@/stores/board'

const board = useBoardStore()
const active = computed(() => board.heroes.find((h) => h.id === board.heroId))

function onChange(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  void board.switchHero(value === '' ? null : value)
}
</script>

<template>
  <header class="sticky top-0 z-10 border-b border-slate-800 bg-slate-900/95 p-3 backdrop-blur">
    <div class="mx-auto flex max-w-md items-center gap-3">
      <div
        class="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-amber-400 text-lg font-bold text-slate-900"
        aria-hidden="true"
      >
        {{ active ? active.display_name.charAt(0) : '★' }}
      </div>
      <div class="min-w-0 flex-1">
        <label class="sr-only" for="hero">Hero</label>
        <select
          id="hero"
          class="w-full rounded-md bg-slate-800 px-2 py-1 text-sm font-semibold text-slate-100"
          :value="board.heroId ?? ''"
          @change="onChange"
        >
          <option value="">All Heroes</option>
          <option v-for="hero in board.heroes" :key="hero.id" :value="hero.id">
            {{ hero.display_name }}
          </option>
        </select>
        <p class="mt-1 truncate text-xs text-slate-400">
          {{ active ? active.rpg_class : 'Guild overview' }}
        </p>
      </div>
      <div v-if="board.totalPoints !== null" class="text-right">
        <p class="text-lg font-bold leading-none text-amber-400">{{ board.totalPoints }}</p>
        <p class="text-[10px] uppercase tracking-wide text-slate-400">Bonuspunkte</p>
      </div>
    </div>
  </header>
</template>
