<script setup lang="ts">
const paths = {
  check: 'm5 12 5 5 9-10',
  send: 'M12 19V5m-6 6 6-6 6 6',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4m0-12.8L17 7M7 17l-1.4 1.4',
  moon: 'M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z',
  back: 'M19 12H5m6-6-6 6 6 6',
  camera: 'M4 8h3l2-3h6l2 3h3v11H4V8Zm8 8.5a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7Z',
}

defineProps<{ name: keyof typeof paths }>()
</script>

<template>
  <svg
    class="h-5 w-5 shrink-0"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path :d="paths[name]" />
  </svg>
</template>
