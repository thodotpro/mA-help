<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { Quest } from '@/api'
import { priority, statusLabel } from '@/quest'

const props = defineProps<{ quest: Quest; featured?: boolean }>()

const level = computed(() => priority(props.quest))
const resolved = computed(() => props.quest.status === 'RESOLVED')
const link = computed(() => ({ name: 'quest', params: { id: props.quest.id } }))
</script>

<template>
  <!-- The next quest: big enough to read while walking. -->
  <RouterLink v-if="featured" :to="link" class="card block overflow-hidden">
    <p class="flex justify-between gap-3 px-4 py-2 text-sm font-bold" :class="level.band">
      <span>{{ level.label }}</span>
      <span class="tabular-nums">+{{ quest.bounty_points }} pts</span>
    </p>
    <div class="p-4">
      <p class="text-2xl font-bold leading-tight">{{ quest.location_hint ?? quest.source_system }}</p>
      <h3 class="mt-1 text-base">{{ quest.quest_title ?? quest.raw_error }}</h3>
      <p v-if="quest.princess_message" class="mt-2 line-clamp-2 text-sm text-muted">
        AI Princess: “{{ quest.princess_message }}”
      </p>
      <p class="mt-3 text-sm text-muted">{{ statusLabel(quest.status) }}</p>
      <span class="btn btn-primary mt-3">Open quest</span>
    </div>
  </RouterLink>

  <RouterLink v-else :to="link" class="flex items-center gap-3 px-4 py-3 active:bg-page">
    <span class="h-2.5 w-2.5 shrink-0 rounded-full" :class="resolved ? 'bg-ok' : level.dot" />
    <span class="min-w-0 flex-1">
      <span class="block font-bold leading-snug">{{ quest.location_hint ?? quest.source_system }}</span>
      <span class="block truncate text-sm text-muted">{{ quest.quest_title ?? quest.raw_error }}</span>
      <span v-if="!resolved" class="block text-xs text-muted">{{ level.label }} · {{ statusLabel(quest.status) }}</span>
    </span>
    <span class="text-sm font-medium tabular-nums">+{{ quest.bounty_points }}</span>
  </RouterLink>
</template>
