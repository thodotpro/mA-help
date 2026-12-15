import { ref } from 'vue'
import { defineStore } from 'pinia'
import { fetchQuests, type Quest } from '@/api'
import { notifyPhone } from '@/notify'
import { playChime } from '@/sound'
import { useAuthStore } from '@/stores/auth'

const POLL_INTERVAL_MS = 1000 // a new quest is routed about a second after it is reported

/** Quests of the signed-in person: a hero's own, or all of them for an admin. */
export const useBoardStore = defineStore('board', () => {
  const quests = ref<Quest[]>([])
  const totalPoints = ref<number | null>(null)
  const offline = ref(false)
  /** Messages about new quests, shown as banners on every page while signed in. */
  const alerts = ref<{ id: string; questId: string; title: string; text: string; urgent: boolean }[]>([])

  function dismiss(id: string) {
    alerts.value = alerts.value.filter((a) => a.id !== id)
  }

  function announce(quest: Quest, admin: boolean) {
    const title = quest.quest_title ?? quest.raw_error
    const urgent = admin ? true : quest.bounty_points >= 150
    alerts.value = [
      ...alerts.value,
      {
        id: quest.id,
        questId: quest.id,
        title: admin ? 'A quest needs your decision' : 'New quest for you',
        text: `${title}${quest.location_hint ? ` · ${quest.location_hint}` : ''}`,
        urgent,
      },
    ]
    setTimeout(() => dismiss(quest.id), 12000)
    const added = alerts.value[alerts.value.length - 1]!
    void notifyPhone(quest.id, added.title, added.text, quest.id)
  }

  let timer: ReturnType<typeof setInterval> | undefined
  let knownIds: Set<string> | undefined // undefined until the first load for this view

  async function poll() {
    try {
      const result = await fetchQuests()
      const fresh = result.quests.filter((q) => knownIds && !knownIds.has(q.id))
      knownIds = new Set(result.quests.map((q) => q.id))
      quests.value = result.quests
      totalPoints.value = result.total_points
      offline.value = false
      // Heroes hear about every new quest of theirs; admins only about quests nobody could take.
      const admin = useAuthStore().isAdmin
      const relevant = admin ? fresh.filter((q) => q.status === 'ESCALATED') : fresh
      relevant.forEach((q) => announce(q, admin))
      if (relevant.length > 0) playChime()
    } catch {
      offline.value = true
    }
  }

  async function start() {
    if (timer) return // already running (started once for the whole session)
    knownIds = undefined
    await poll()
    timer ??= setInterval(poll, POLL_INTERVAL_MS)
  }

  function stop() {
    clearInterval(timer)
    timer = undefined
  }

  /** Forget everything of the previous account (sign-out). */
  function clear() {
    stop()
    quests.value = []
    alerts.value = []
    totalPoints.value = null
    knownIds = undefined
  }

  return { quests, totalPoints, offline, alerts, dismiss, start, stop, clear }
})
