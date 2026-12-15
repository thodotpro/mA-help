import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { demoLogin, fetchMe, getToken, setToken, updateMe, type Hero } from '@/api'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<Hero | null>(null)
  const isAdmin = computed(() => user.value?.role === 'admin')
  const label = computed(() => user.value?.nickname || user.value?.display_name.replace(/\s*\(.*\)$/, '') || '')

  /** Restore the session after a reload. Returns false if there is no valid token. */
  async function restore(): Promise<boolean> {
    if (user.value) return true
    if (!getToken()) return false
    try {
      user.value = await fetchMe()
      return true
    } catch {
      return false // an invalid token was already cleared via the 401 handler
    }
  }

  async function login(userId: string) {
    const result = await demoLogin(userId)
    setToken(result.token)
    user.value = result.user
  }

  function logout() {
    setToken(null)
    user.value = null
  }

  async function saveProfile(fields: { avatar?: string; nickname?: string; is_available?: boolean }) {
    user.value = await updateMe(fields)
  }

  return { user, isAdmin, label, restore, login, logout, saveProfile }
})
