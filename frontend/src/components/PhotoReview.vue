<script setup lang="ts">
import { onMounted, ref } from 'vue'

defineProps<{ image: string; criteria: string | null; error: string }>()
const emit = defineEmits<{ send: []; retake: []; cancel: [] }>()

const sendButton = ref<HTMLButtonElement | null>(null)
onMounted(() => sendButton.value?.focus())
</script>

<template>
  <div
    class="fixed inset-0 z-20 overflow-y-auto bg-page pt-safe"
    role="dialog"
    aria-modal="true"
    aria-label="Check your photo"
    @keydown.esc="emit('cancel')"
  >
    <div class="mx-auto flex min-h-full max-w-md flex-col gap-3 p-4 pb-safe">
      <h2 class="text-xl font-bold">Check your photo</h2>
      <p v-if="criteria" class="text-sm text-muted">It should show: {{ criteria }}</p>
      <img
        :src="`data:image/jpeg;base64,${image}`"
        alt="The photo you are about to send"
        class="min-h-0 w-full flex-1 rounded-xl border border-line bg-page object-contain"
      />
      <p class="text-sm text-muted">
        A local AI model checks the photo and can be wrong. The photo is saved on the server.
      </p>
      <p v-if="error" class="text-sm text-danger" role="alert">{{ error }}</p>
      <button ref="sendButton" class="btn btn-primary" @click="emit('send')">Send photo</button>
      <div class="flex gap-3">
        <button class="btn btn-secondary" @click="emit('cancel')">Cancel</button>
        <button class="btn btn-secondary" @click="emit('retake')">Choose another</button>
      </div>
    </div>
  </div>
</template>
