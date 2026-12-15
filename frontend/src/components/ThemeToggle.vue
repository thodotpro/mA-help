<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import { dark, toggleTheme } from '@/theme'
</script>

<template>
  <button
    class="flex h-12 w-12 shrink-0 items-center justify-center"
    :aria-label="dark ? 'Switch to light mode' : 'Switch to dark mode'"
    :title="dark ? 'Light mode' : 'Dark mode'"
    @click="toggleTheme"
  >
    <AppIcon :name="dark ? 'sun' : 'moon'" />
  </button>
</template>
