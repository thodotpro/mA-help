<script setup lang="ts">
const emit = defineEmits<{ ok: []; cancel: [] }>()
</script>

<template>
  <div class="fixed inset-0 z-30 flex items-end bg-black/50 sm:items-center" role="dialog" aria-modal="true" aria-label="Camera access">
    <div class="mx-auto w-full max-w-md space-y-3 rounded-t-2xl bg-surface p-5 pb-safe sm:rounded-2xl">
      <h2 class="text-xl font-bold">Why we need the camera</h2>
      <p class="text-sm">
        mAIhelp uses the camera only to take the proof photo for this quest. You see the photo
        and confirm it before anything is sent. Nothing is recorded in the background.
      </p>
      <button class="btn btn-primary" @click="emit('ok')">Continue</button>
      <button class="btn btn-secondary" @click="emit('cancel')">Not now</button>
    </div>
  </div>
</template>
