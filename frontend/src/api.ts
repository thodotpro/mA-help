export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export interface Hero {
  id: string
  display_name: string
  rpg_class: string
  skills: string[]
  is_available: boolean
  total_points: number
}

export interface Quest {
  id: string
  source_system: string
  raw_error: string
  location_hint: string | null
  error_category: string | null
  assigned_hero_id: string | null
  quest_title: string | null
  princess_message: string | null
  verification_criteria: string | null
  bounty_points: number
  status: string
  created_at: string
}

export interface QuestList {
  quests: Quest[]
  total_points: number | null
}

async function get<T>(path: string, heroId: string | null = null): Promise<T> {
  const headers: Record<string, string> = heroId ? { 'X-Hero-Id': heroId } : {}
  const response = await fetch(`${API_BASE_URL}${path}`, { headers })
  if (!response.ok) throw new Error(`${path} failed with ${response.status}`)
  return (await response.json()) as T
}

export const fetchHeroes = () => get<Hero[]>('/v1/heroes')
export const fetchQuests = (heroId: string | null) => get<QuestList>('/v1/quests', heroId)
