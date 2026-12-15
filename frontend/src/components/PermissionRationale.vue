<script setup lang="ts">
defineProps<{ title: string; text: string; ok?: string }>()
const emit = defineEmits<{ ok: []; cancel: [] }>()
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-end bg-black/50 sm:items-center" role="dialog" aria-modal="true" :aria-label="title">
    <div class="mx-auto w-full max-w-md space-y-3 rounded-t-2xl bg-surface p-5 pb-safe sm:rounded-2xl">
      <h2 class="text-xl font-bold">{{ title }}</h2>
      <p class="text-sm">{{ text }}</p>
      <button class="btn btn-primary" @click="emit('ok')">{{ ok ?? 'Continue' }}</button>
      <button class="btn btn-secondary" @click="emit('cancel')">Not now</button>
    </div>
  </div>
</template>
