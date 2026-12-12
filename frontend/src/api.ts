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

export interface Message {
  id: number
  quest_id: string
  sender: 'AI_PRINCESS' | 'HERO' | 'SYSTEM'
  body: string
  created_at: string
}

export interface QuestDetail extends Quest {
  messages: Message[]
}

export interface QuestList {
  quests: Quest[]
  total_points: number | null
}

async function request<T>(
  method: 'GET' | 'POST',
  path: string,
  heroId: string | null = null,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = heroId ? { 'X-Hero-Id': heroId } : {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) throw new Error(`${path} failed with ${response.status}`)
  return (await response.json()) as T
}

const get = <T>(path: string, heroId: string | null = null) => request<T>('GET', path, heroId)

export const fetchHeroes = () => get<Hero[]>('/v1/heroes')
export const fetchQuests = (heroId: string | null) => get<QuestList>('/v1/quests', heroId)
export const fetchQuest = (id: string) => get<QuestDetail>(`/v1/quests/${id}`)
export const claimQuest = (id: string, heroId: string) =>
  request<Quest>('POST', `/v1/quests/${id}/claim`, heroId)
export interface PhotoResult {
  verified: boolean
  status: string
  princess_reply: string | null
  points_awarded: number
}

export const sendPhoto = (id: string, heroId: string, imageBase64: string) =>
  request<PhotoResult>('POST', `/v1/quests/${id}/photo`, heroId, {
    image_base64: imageBase64,
  })
export const sendChat = (id: string, heroId: string, message: string) =>
  request<{ messages: Message[] }>('POST', `/v1/quests/${id}/chat`, heroId, { message })
