<script setup lang="ts">
import UserAvatar from '@/components/UserAvatar.vue'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { fetchDemoUsers, type DemoUser } from '@/api'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const users = ref<DemoUser[]>([])
const error = ref('')
const busy = ref('')

const roleLabel = { hero: 'Employee', signer: 'Employee (signing authority)', admin: 'Administrator' }

async function load() {
  try {
    users.value = await fetchDemoUsers()
    error.value = ''
  } catch {
    error.value = 'No connection to the mAIhelp server.'
  }
}

async function signIn(user: DemoUser) {
  busy.value = user.id
  try {
    await auth.login(user.id)
    await router.push(auth.isAdmin ? '/admin' : '/')
  } catch {
    error.value = 'Sign-in failed. Please try again.'
  } finally {
    busy.value = ''
  }
}

onMounted(load)
</script>

<template>
  <main class="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 p-4 pt-safe pb-safe">
    <div>
      <h1 class="text-3xl font-bold">m<span class="text-accent">AI</span>help</h1>
      <p class="mt-1 text-muted">Sign in with your company account.</p>
    </div>

    <section class="card divide-y divide-line">
      <button
        v-for="user in users"
        :key="user.id"
        class="flex min-h-14 w-full items-center gap-3 px-4 py-3 text-left disabled:opacity-50"
        :disabled="!!busy"
        @click="signIn(user)"
      >
        <UserAvatar :name="user.display_name" />
        <span class="flex-1">
          <span class="block font-bold">{{ user.display_name.replace(/\s*\(.*\)$/, '') }}</span>
          <span class="block text-sm text-muted">{{ roleLabel[user.role] }}</span>
        </span>
        <span v-if="busy === user.id" class="text-sm text-muted">Signing in…</span>
      </button>
    </section>

    <p v-if="error" class="rounded-xl bg-danger-tint px-4 py-3 text-sm text-danger" role="alert">
      {{ error }}
      <button class="ml-2 font-bold underline" @click="load">Try again</button>
    </p>
    <p class="text-sm text-muted">
      Demo: these accounts stand in for the company single sign-on (OpenID Connect). Role and
      permissions are checked by the server in the same way as in production.
    </p>
  </main>
</template>
