import { LocalNotifications } from '@capacitor/local-notifications'
import { Capacitor } from '@capacitor/core'

const ASKED_KEY = 'maihelp.notifications-asked'
const native = Capacitor.isNativePlatform()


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
