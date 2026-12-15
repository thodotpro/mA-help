import { ref } from 'vue'
import { defineStore } from 'pinia'
import { fetchQuests, type Quest } from '@/api'
import { playChime } from '@/sound'

const POLL_INTERVAL_MS = 2000

/** Quests of the signed-in person: a hero's own, or all of them for an admin. */
export const useBoardStore = defineStore('board', () => {
  const quests = ref<Quest[]>([])
  const totalPoints = ref<number | null>(null)
  const offline = ref(false)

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
      if (fresh.length > 0) playChime()
    } catch {
      offline.value = true
    }
  }

  async function start() {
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
    totalPoints.value = null
    knownIds = undefined
  }

  return { quests, totalPoints, offline, start, stop, clear }
})
