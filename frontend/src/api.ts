export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export type Role = 'hero' | 'signer' | 'admin'
export type Skill = 'electrician' | 'network_ops' | 'authorized_signer' | 'general'

export interface Hero {
  id: string
  display_name: string
  rpg_class: string
  skills: string[]
  is_available: boolean
  total_points: number
  role: Role
  avatar: string
  nickname: string | null
}

export interface Me extends Hero {
  open_quests: number
}

export interface DemoUser {
  id: string
  display_name: string
  role: Role
  avatar: string
}

export interface KnowledgeEntry {
  id: number
  category: string
  location_key: string
  instructions: string
  is_active: number
}

export interface AuditEntry {
  id: number
  actor_id: string
  action: string
  target: string
  detail: Record<string, unknown>
  created_at: string
}

export interface LedgerEntry {
  id: number
  hero_id: string
  hero_name: string
  quest_id: string
  quest_title: string | null
  delta_points: number
  reason: string
  created_at: string
}

export type LeaderboardMode = 'off' | 'anonymous' | 'named'
export interface Leaderboard {
  mode: LeaderboardMode
  entries: { rank: number; name: string; avatar: string; points: number; you: boolean }[]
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
  escalation_reason: string | null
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

const TOKEN_KEY = 'maihelp.token'
// Demo: localStorage. The real app keeps the token in the Keychain / Keystore (PRD chapter 12).
export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (token: string | null) =>
  token ? localStorage.setItem(TOKEN_KEY, token) : localStorage.removeItem(TOKEN_KEY)

/** Called when the server says the token is missing, expired or invalid. */
let onUnauthorized: () => void = () => {}
export const setUnauthorizedHandler = (handler: () => void) => (onUnauthorized = handler)

type Method = 'GET' | 'POST' | 'PATCH' | 'PUT'

/** A failed request; the status tells the screens whether the thing they show still exists. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (response.status === 401 && token) onUnauthorized()
  if (!response.ok) throw new ApiError(`${path} failed with ${response.status}`, response.status)
  return (await response.json()) as T
}

const get = <T>(path: string) => request<T>('GET', path)

// Sign-in (demo accounts stand in for the company SSO)
export const fetchConfig = () => get<{ demo_mode: boolean }>('/v1/config')
export const fetchDemoUsers = () => get<DemoUser[]>('/v1/auth/demo-users')
export const demoLogin = (userId: string) =>
  request<{ token: string; user: Hero }>('POST', '/v1/auth/demo-login', { user_id: userId })
export const fetchMe = () => get<Me>('/v1/me')
export const updateMe = (fields: { avatar?: string; nickname?: string; is_available?: boolean }) =>
  request<Hero>('PATCH', '/v1/me', fields)
export const fetchMyLedger = () => get<LedgerEntry[]>('/v1/me/ledger')
export const fetchLeaderboard = () => get<Leaderboard>('/v1/leaderboard')

// Quests (what the server returns depends on the role)
export const fetchHeroes = () => get<Hero[]>('/v1/heroes')
export const fetchQuests = () => get<QuestList>('/v1/quests')
export const fetchQuest = (id: string) => get<QuestDetail>(`/v1/quests/${id}`)
export const claimQuest = (id: string) => request<Quest>('POST', `/v1/quests/${id}/claim`)
export interface PhotoResult {
  verified: boolean
  status: string
  princess_reply: string | null
  points_awarded: number
}

export const sendPhoto = (id: string, imageBase64: string) =>
  request<PhotoResult>('POST', `/v1/quests/${id}/photo`, { image_base64: imageBase64 })
export const sendChat = (id: string, message: string) =>
  request<{ messages: Message[] }>('POST', `/v1/quests/${id}/chat`, { message })

// Administration
export const updateEmployee = (
  id: string,
  fields: { skills?: Skill[]; role?: Role; is_available?: boolean },
) => request<Hero>('PATCH', `/v1/admin/employees/${id}`, fields)
export const createEmployee = (fields: {
  id: string
  display_name: string
  skills: Skill[]
  role: Role
}) => request<Hero>('POST', '/v1/admin/employees', fields)
export const fetchKnowledge = () => get<KnowledgeEntry[]>('/v1/admin/knowledge')
export const createKnowledge = (fields: Omit<KnowledgeEntry, 'id' | 'is_active'>) =>
  request<KnowledgeEntry>('POST', '/v1/admin/knowledge', fields)
export const updateKnowledge = (id: number, fields: Partial<Omit<KnowledgeEntry, 'id' | 'is_active'>> & { is_active?: boolean }) =>
  request<KnowledgeEntry>('PATCH', `/v1/admin/knowledge/${id}`, fields)
export const fetchAudit = () => get<AuditEntry[]>('/v1/admin/audit')
export const fetchLedger = () => get<LedgerEntry[]>('/v1/admin/ledger')
export const fetchSettings = () => get<{ leaderboard_mode: LeaderboardMode }>('/v1/admin/settings')
export const saveSettings = (leaderboard_mode: LeaderboardMode) =>
  request<{ leaderboard_mode: LeaderboardMode }>('PUT', '/v1/admin/settings', { leaderboard_mode })
export const assignQuest = (questId: string, heroId: string) =>
  request<Quest>('POST', `/v1/admin/quests/${questId}/assign`, { hero_id: heroId })
export const createDemoQuest = (fields: {
  source_system: string
  raw_error: string
  location_hint: string
}) => request<Quest>('POST', '/v1/admin/quests', fields)
export const resetDemo = () => request<{ status: string }>('POST', '/v1/demo/reset')
