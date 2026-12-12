<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { Quest } from '@/api'

const props = defineProps<{ quest: Quest }>()

const urgency = computed(() => {
  const points = props.quest.bounty_points
  if (points >= 150) return { label: 'Urgent', classes: 'bg-red-600 text-white' }
  if (points >= 75) return { label: 'High', classes: 'bg-orange-500 text-slate-900' }
  return { label: 'Normal', classes: 'bg-sky-600 text-white' }
})

const resolved = computed(() => props.quest.status === 'RESOLVED')
</script>

<template>
  <RouterLink
    :to="{ name: 'quest', params: { id: quest.id } }"
    class="block overflow-hidden rounded-xl border border-slate-700 bg-slate-900 shadow-lg active:border-amber-400"
    :class="{ 'opacity-60': resolved }"
  >
    <div
      class="flex items-center justify-between px-3 py-1 text-xs font-bold uppercase tracking-wide"
      :class="resolved ? 'bg-emerald-700 text-white' : urgency.classes"
    >
      <span>{{ resolved ? 'Resolved' : urgency.label }}</span>
      <span>+{{ quest.bounty_points }} pts</span>
    </div>
    <div class="space-y-2 p-3">
      <h2 class="text-base font-bold text-amber-300">{{ quest.quest_title ?? quest.raw_error }}</h2>
      <p v-if="quest.location_hint" class="text-xs text-slate-400">📍 {{ quest.location_hint }}</p>
      <p
        v-if="quest.princess_message"
        class="rounded-lg bg-slate-800 p-2 text-sm italic text-slate-200"
      >
        👸 “{{ quest.princess_message }}”
      </p>
      <p class="text-[11px] uppercase tracking-wide text-slate-500">{{ quest.status.replace(/_/g, ' ') }}</p>
    </div>
  </RouterLink>
</template>
