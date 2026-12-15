<script setup lang="ts">
import { onMounted, ref } from 'vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { pickAvatar } from '@/camera'
import AppHeader from '@/components/AppHeader.vue'
import { fetchMyLedger, type LedgerEntry } from '@/api'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const nickname = ref(auth.user?.nickname ?? '')
const ledger = ref<LedgerEntry[]>([])
const message = ref('')

const SKILL_LABELS: Record<string, string> = {
  electrician: 'Electrics',
  network_ops: 'Network',
  authorized_signer: 'Signing authority',
  general: 'General',
}

async function choosePicture() {
  const avatar = await pickAvatar()
  if (avatar) await save({ avatar })
  else message.value = 'No picture chosen.'
}

async function save(fields: { avatar?: string; nickname?: string; is_available?: boolean }) {
  try {
    await auth.saveProfile(fields)
    message.value = 'Saved.'
  } catch {
    message.value = 'Could not save. Please try again.'
  }
}

onMounted(async () => {
  ledger.value = await fetchMyLedger().catch(() => [])
})
</script>

<template>
  <AppHeader :points="auth.user?.total_points ?? 0" />
  <main v-if="auth.user" class="mx-auto max-w-md space-y-5 p-4 pb-28">
    <section class="card space-y-3 p-4">
      <h2 class="text-sm font-bold text-muted">Duty</h2>
      <label class="flex min-h-12 items-center justify-between gap-3">
        <span>
          <span class="block font-bold">{{ auth.user.is_available ? 'On duty' : 'Off duty' }}</span>
          <span class="block text-sm text-muted">Off duty: no new quests are assigned to you.</span>
        </span>
        <input
          type="checkbox"
          class="h-6 w-6"
          :checked="auth.user.is_available"
          aria-label="On duty"
          @change="save({ is_available: ($event.target as HTMLInputElement).checked })"
        />
      </label>
    </section>

    <section class="card space-y-3 p-4">
      <h2 class="text-sm font-bold text-muted">Looks</h2>
      <div class="flex items-center gap-4">
        <UserAvatar :src="auth.user.avatar" :name="auth.label" size="lg" />
        <div class="flex flex-col gap-1">
          <button class="btn btn-secondary" @click="choosePicture">
            {{ auth.user.avatar ? 'Change picture' : 'Add a picture' }}
          </button>
          <button v-if="auth.user.avatar" class="min-h-12 text-sm text-muted underline" @click="save({ avatar: '' })">
            Remove picture
          </button>
        </div>
      </div>
      <form class="flex gap-2" @submit.prevent="save({ nickname })">
        <input
          v-model="nickname"
          class="min-h-12 min-w-0 flex-1 rounded-xl border border-line bg-surface px-4 text-base"
          placeholder="Display name"
          aria-label="Display name"
          maxlength="30"
        />
        <button class="btn btn-secondary !w-auto">Save</button>
      </form>
      <p v-if="message" class="text-sm text-muted" role="status">{{ message }}</p>
    </section>

    <section class="card space-y-2 p-4">
      <h2 class="text-sm font-bold text-muted">Role and skills</h2>
      <p class="font-bold">{{ auth.user.rpg_class }}</p>
      <p class="flex flex-wrap gap-2">
        <span v-for="skill in auth.user.skills" :key="skill" class="rounded-full bg-page px-3 py-1 text-sm">
          {{ SKILL_LABELS[skill] ?? skill }}
        </span>
      </p>
      <p class="text-sm text-muted">Role and skills are set by an administrator according to your qualification.</p>
    </section>

    <section>
      <h2 class="mb-2 text-sm font-bold text-muted">Points account</h2>
      <p v-if="!ledger.length" class="card px-4 py-6 text-center text-sm text-muted">No points yet.</p>
      <ul v-else class="card divide-y divide-line">
        <li v-for="entry in ledger" :key="entry.id" class="flex items-center justify-between gap-3 px-4 py-3">
          <span class="min-w-0">
            <span class="block truncate font-medium">{{ entry.quest_title ?? entry.reason }}</span>
            <span class="block text-xs text-muted">{{ entry.created_at }}</span>
          </span>
          <span class="font-bold tabular-nums">+{{ entry.delta_points }}</span>
        </li>
      </ul>
    </section>
  </main>
</template>
