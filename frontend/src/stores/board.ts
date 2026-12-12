import { ref } from 'vue'
import { defineStore } from 'pinia'
import { fetchHeroes, fetchQuests, type Hero, type Quest } from '@/api'
import { playChime } from '@/sound'

const POLL_INTERVAL_MS = 2000
const STORAGE_KEY = 'maihelp.heroId'

/** `null` means the "All Heroes" view. */
export const useBoardStore = defineStore('board', () => {
  const heroes = ref<Hero[]>([])
  const heroId = ref<string | null>(localStorage.getItem(STORAGE_KEY))
  const quests = ref<Quest[]>([])
  const totalPoints = ref<number | null>(null)
  const offline = ref(false)

  let timer: ReturnType<typeof setInterval> | undefined
  let knownIds: Set<string> | undefined // undefined until the first load for this view

  async function poll() {
    const requestedHero = heroId.value
    try {
      const result = await fetchQuests(requestedHero)
      if (requestedHero !== heroId.value) return // hero was switched meanwhile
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
    try {
      heroes.value = await fetchHeroes()
      if (heroId.value && !heroes.value.some((h) => h.id === heroId.value)) heroId.value = null
    } catch {
      offline.value = true
    }
    await poll()
    timer ??= setInterval(poll, POLL_INTERVAL_MS)
  }

  function stop() {
    clearInterval(timer)
    timer = undefined
  }

  async function switchHero(id: string | null) {
    heroId.value = id
    if (id) localStorage.setItem(STORAGE_KEY, id)
    else localStorage.removeItem(STORAGE_KEY)
    quests.value = []
    knownIds = undefined // quests of the new hero are not "new"
    await poll()
  }

  return { heroes, heroId, quests, totalPoints, offline, start, stop, switchHero }
})
