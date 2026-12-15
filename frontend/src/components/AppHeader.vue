<script setup lang="ts">
import UserAvatar from '@/components/UserAvatar.vue'
import { RouterLink, useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { useAuthStore } from '@/stores/auth'
import { useBoardStore } from '@/stores/board'

withDefaults(defineProps<{ points?: number | null; wide?: boolean }>(), { points: null, wide: false })

const auth = useAuthStore()
const board = useBoardStore()
const router = useRouter()

async function logout() {
  board.clear()
  auth.logout()
  await router.push({ name: 'login' })
}

const tabs = [
  { to: '/', label: 'Quests', icon: 'quests' as const },
  { to: '/ranking', label: 'Ranking', icon: 'ranking' as const },
  { to: '/profile', label: 'Profile', icon: 'profile' as const },
]
</script>

<template>
  <header class="sticky top-0 z-10 border-b border-line bg-surface pt-safe">
    <div class="mx-auto px-4 pb-2" :class="wide ? 'max-w-5xl' : 'max-w-md'">
      <div class="flex items-center justify-between gap-3 py-1">
        <h1 class="text-xl font-bold">m<span class="text-accent">AI</span>help<span v-if="auth.isAdmin" class="ml-2 text-sm font-medium text-muted">Admin</span></h1>
        <div class="flex items-center gap-1">
          <p v-if="points !== null" class="text-sm text-muted">
            <span class="font-bold tabular-nums text-ink">{{ points }}</span> Bonuspunkte
          </p>
          <ThemeToggle />
          <button class="min-h-12 px-2 text-sm font-medium text-muted" @click="logout">Sign out</button>
        </div>
      </div>
      <p v-if="auth.user" class="flex items-center gap-2 text-sm text-muted">
        <UserAvatar :src="auth.user.avatar" :name="auth.label" size="sm" />
        <span class="font-bold text-ink">{{ auth.label }}</span>
        <span>· {{ auth.user.rpg_class }}</span>
        <span v-if="!auth.isAdmin && !auth.user.is_available" class="rounded bg-warn-tint px-1.5 text-warn">Off duty</span>
      </p>
    </div>
  </header>
  <!-- Primary navigation sits in the thumb zone (Material 3 navigation bar / Apple tab bar). -->
  <nav
    v-if="!auth.isAdmin"
    class="pb-safe fixed inset-x-0 bottom-0 z-10 border-t border-line bg-surface"
    aria-label="Main"
  >
    <div class="mx-auto flex max-w-md">
      <RouterLink
        v-for="tab in tabs"
        :key="tab.to"
        :to="tab.to"
        class="flex min-h-16 flex-1 flex-col items-center justify-center gap-0.5 text-xs font-medium text-muted"
        active-class="font-bold !text-accent"
        exact-active-class="font-bold !text-accent"
      >
        <AppIcon :name="tab.icon" />
        {{ tab.label }}
      </RouterLink>
    </div>
  </nav>
</template>
