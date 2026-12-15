import { Capacitor, registerPlugin } from '@capacitor/core'
import type { Router } from 'vue-router'
import { API_BASE_URL, getToken } from '@/api'

interface QuestWatcherPlugin {
  start(options: { baseUrl: string; token: string; admin: boolean }): Promise<void>
  stop(): Promise<void>
  addListener(event: 'notificationTapped', handler: (data: { questId: string }) => void): Promise<unknown>
}

// Native part: a foreground service that keeps asking for new quests while the app is in the
// background (the web view is frozen there) and shows a phone notification for each new one.
const QuestWatcher = registerPlugin<QuestWatcherPlugin>('QuestWatcher')
const native = Capacitor.isNativePlatform()

export function startWatcher(admin: boolean): void {
  const token = getToken()
  if (native && token) void QuestWatcher.start({ baseUrl: API_BASE_URL, token, admin }).catch(() => {})
}

export function stopWatcher(): void {
  if (native) void QuestWatcher.stop().catch(() => {})
}

/** Tapping a phone notification opens the quest (or the admin page). */
export function openQuestOnTap(router: Router, isAdmin: () => boolean): void {
  if (!native) return
  void QuestWatcher.addListener('notificationTapped', ({ questId }) => {
    void router.push(isAdmin() ? { name: 'admin' } : { name: 'quest', params: { id: questId } })
  })
}
