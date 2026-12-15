<script setup lang="ts">
import { ref, watch } from 'vue'
import { RouterView, useRouter } from 'vue-router'
import PermissionRationale from '@/components/PermissionRationale.vue'
import { alreadyAsked, requestPermission } from '@/notify'
import { openQuestOnTap, startWatcher, stopWatcher } from '@/watcher'
import NotificationBanners from '@/components/NotificationBanners.vue'
import { useAuthStore } from '@/stores/auth'
import { useBoardStore } from '@/stores/board'
import ConnectionBanner from '@/components/ConnectionBanner.vue'

// One poll for the whole session, so a new quest is announced on every page.
const auth = useAuthStore()
const board = useBoardStore()
const router = useRouter()
openQuestOnTap(router, () => auth.isAdmin)

// Explain notifications once after sign-in, then show the system permission dialog.
const askingNotifications = ref(false)
const answerNotifications = async (allow: boolean) => {
  askingNotifications.value = false
  if (allow) await requestPermission()
  else localStorage.setItem('maihelp.notifications-asked', '1')
}
watch(
  () => auth.user?.id,
  (id) => {
    if (id) {
      void board.start()
      startWatcher(auth.isAdmin)
      askingNotifications.value = !alreadyAsked()
    } else {
      board.stop()
      stopWatcher()
    }
  },
  { immediate: true },
)
</script>

<template>
  <div class="min-h-dvh bg-page font-sans text-ink antialiased">
    <ConnectionBanner />
    <NotificationBanners />
    <PermissionRationale
      v-if="askingNotifications"
      title="Get notified about new quests"
      text="mAIhelp can show a message on your phone when a new quest is assigned to you, even if the app is in the background. You can turn this off at any time in the phone settings."
      ok="Allow notifications"
      @ok="answerNotifications(true)"
      @cancel="answerNotifications(false)"
    />
    <RouterView />
  </div>
</template>
