<script setup lang="ts">
const paths = {
  check: 'm5 12 5 5 9-10',
  send: 'M12 19V5m-6 6 6-6 6 6',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4m0-12.8L17 7M7 17l-1.4 1.4',
  moon: 'M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z',
  back: 'M19 12H5m6-6-6 6 6 6',
  quests: 'M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01',
  ranking: 'M5 20v-7h4v7M10 20V5h4v15M15 20v-10h4v10',
  profile: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 8c0-3.500 3-6 7-6s7 2.500 7 6',
  close: 'M6 6l12 12M18 6 6 18',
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
