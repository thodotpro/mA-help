<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import HeroSwitcher from '@/components/HeroSwitcher.vue'
import QuestCard from '@/components/QuestCard.vue'
import { useBoardStore } from '@/stores/board'

const board = useBoardStore()

onMounted(() => void board.start())
onBeforeUnmount(() => board.stop())
</script>

<template>
  <HeroSwitcher />
  <main class="mx-auto max-w-md space-y-3 p-3">
    <p v-if="board.offline" class="rounded-md bg-red-900/60 p-2 text-center text-xs text-red-200">
      Cannot reach the mAIhelp server. Retrying…
    </p>
    <p v-if="!board.offline && board.quests.length === 0" class="py-16 text-center text-sm text-slate-500">
      No quests right now. The realm is quiet.
    </p>
    <QuestCard v-for="quest in board.quests" :key="quest.id" :quest="quest" />
  </main>
</template>
