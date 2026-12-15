import { createRouter, createWebHistory } from 'vue-router'
import { setToken, setUnauthorizedHandler } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useBoardStore } from '@/stores/board'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue') },
    { path: '/', name: 'home', component: () => import('../views/HomeView.vue'), meta: { role: 'hero' } },
    {
      path: '/quest/:id',
      name: 'quest',
      component: () => import('../views/QuestView.vue'),
      props: true,
      meta: { role: 'hero' },
    },
    { path: '/profile', name: 'profile', component: () => import('../views/ProfileView.vue'), meta: { role: 'hero' } },
    { path: '/ranking', name: 'ranking', component: () => import('../views/LeaderboardView.vue') },
    { path: '/admin', name: 'admin', component: () => import('../views/AdminView.vue'), meta: { role: 'admin' } },
  ],
})

// Every page except the login needs a signed-in person, and each role has its own pages.
router.beforeEach(async (to) => {
  const auth = useAuthStore()
  const signedIn = await auth.restore()
  if (to.name === 'login') return signedIn ? (auth.isAdmin ? '/admin' : '/') : true
  if (!signedIn) return { name: 'login' }
  if (to.meta.role === 'admin' && !auth.isAdmin) return '/'
  if (to.meta.role === 'hero' && auth.isAdmin) return '/admin'
  return true
})

setUnauthorizedHandler(() => {
  setToken(null)
  useAuthStore().logout()
  useBoardStore().clear()
  void router.push({ name: 'login' })
})

export default router
