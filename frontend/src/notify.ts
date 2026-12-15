import { LocalNotifications } from '@capacitor/local-notifications'
import { Capacitor } from '@capacitor/core'
import type { Router } from 'vue-router'

const ASKED_KEY = 'maihelp.notifications-asked'
const native = Capacitor.isNativePlatform()
const CHANNEL = 'quests'

/** Android 8+ shows notifications only in a channel the app created. */
async function ensureChannel(): Promise<void> {
  await LocalNotifications.createChannel({
    id: CHANNEL,
    name: 'New quests',
    description: 'A quest was assigned to you or needs a decision',
    importance: 4,
    visibility: 1,
  })
}

/** True once the person was asked, so the explanation is shown only one time. */
export const alreadyAsked = () => !native || !!localStorage.getItem(ASKED_KEY)

export async function requestPermission(): Promise<boolean> {
  localStorage.setItem(ASKED_KEY, '1')
  if (!native) return false
  try {
    return (await LocalNotifications.requestPermissions()).display === 'granted'
  } catch {
    return false
  }
}

/** A message in the phone's notification shade. Only used while the app is in the background. */
export async function notifyPhone(id: string, title: string, body: string, questId: string): Promise<void> {
  if (!native || document.visibilityState === 'visible') return
  try {
    if ((await LocalNotifications.checkPermissions()).display !== 'granted') return
    await ensureChannel()
    // Android needs a numeric id; the same quest always maps to the same one.
    const numeric = [...id].reduce((h, c) => (h * 31 + c.charCodeAt(0)) | 0, 7) & 0x7fffffff
    await LocalNotifications.schedule({
      notifications: [{ id: numeric, title, body, channelId: CHANNEL, extra: { questId } }],
    })
  } catch (error) {
    // Notifications are a convenience; the in-app banner still works.
    console.warn('Phone notification failed', JSON.stringify(error), String(error))
  }
}

/** Tapping the notification opens the quest. */
export function openQuestOnTap(router: Router, isAdmin: () => boolean): void {
  if (!native) return
  void LocalNotifications.addListener('localNotificationActionPerformed', (event) => {
    const questId = event.notification.extra?.questId as string | undefined
    if (isAdmin()) void router.push({ name: 'admin' })
    else if (questId) void router.push({ name: 'quest', params: { id: questId } })
  })
}
