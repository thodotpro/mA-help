<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ src?: string; name: string; size?: 'sm' | 'md' | 'lg' }>(), {
  src: '',
  size: 'md',
})
// Without a picture the initials stand in for it.
const initials = computed(
  () =>
    props.name
      .replace(/\s*\(.*\)$/, '')
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]!.toUpperCase())
      .join('') || '?',
)
const box = computed(() => ({ sm: 'h-8 w-8 text-xs', md: 'h-10 w-10 text-sm', lg: 'h-20 w-20 text-2xl' })[props.size])
</script>

<template>
  <img v-if="src" :src="src" alt="" class="shrink-0 rounded-full border border-line object-cover" :class="box" />
  <span
    v-else
    class="flex shrink-0 items-center justify-center rounded-full bg-accent font-bold text-white"
    :class="box"
    aria-hidden="true"
  >
    {{ initials }}
  </span>
</template>
