<script setup lang="ts">
import { RouterView } from 'vue-router'
import ConnectionBanner from '@/components/ConnectionBanner.vue'
</script>

<template>
  <div class="min-h-dvh bg-page font-sans text-ink antialiased">
    <ConnectionBanner />
    <RouterView />
  </div>
</template>
