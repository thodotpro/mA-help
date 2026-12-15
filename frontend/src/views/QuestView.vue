<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ApiError, claimQuest, fetchQuest, sendChat, sendPhoto, type Message, type QuestDetail } from '@/api'
import AppIcon from '@/components/AppIcon.vue'
import PermissionRationale from '@/components/PermissionRationale.vue'
import PhotoReview from '@/components/PhotoReview.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import VictoryModal from '@/components/VictoryModal.vue'
import { capturePhoto } from '@/camera'
import { Capacitor } from '@capacitor/core'
import { priority, statusLabel } from '@/quest'
import { useAuthStore } from '@/stores/auth'
import { useBoardStore } from '@/stores/board'

const props = defineProps<{ id: string }>()
const auth = useAuthStore()
const board = useBoardStore()
const router = useRouter()
const victory = ref<{ points: number } | null>(null)

const quest = ref<QuestDetail | null>(null)
const messages = ref<Message[]>([])
const draft = ref('')
const sending = ref(false)
const inspecting = ref(false)
const error = ref('')
const stream = ref<HTMLElement | null>(null)
/** Why the last photo was rejected; shown next to the photo itself. */
const rejection = computed(() =>
  // Not while a new photo is being checked: the old reason would look like the answer to it.
  quest.value?.status === 'NEEDS_RETRY' && !inspecting.value
    ? [...messages.value].reverse().find((m) => m.sender === 'AI_PRINCESS')?.body
    : undefined,
)
/** One sentence that says what happens next, for someone using the app the first time. */
/** The quest is on the board a second after it was reported; its text follows a few seconds later. */
const preparing = computed(() => !!quest.value && !quest.value.princess_message)
const nextStep = computed(() => {
  if (preparing.value) return 'The AI is writing the quest. This takes a few seconds.'
  if (!open.value) return 'Nothing left to do. The points are credited.'
  if (inspecting.value) return 'Wait while the photo is checked.'
  if (quest.value?.status === 'WAITING_FOR_HERO') return 'Accept the quest, then go to the location.'
  if (quest.value?.status === 'NEEDS_RETRY') return 'Correct it and send a new photo.'
  return 'Fix the problem, then send a photo as proof.'
})
/** Photo waiting for the hero's OK; nothing is sent before that. */
const preview = ref<string | null>(null)
const sentPhoto = ref<string | null>(null)
const photoError = ref('')

const PHOTO_MESSAGES = ['Proof photo', '\u{1F4F7} Proof photo'] // current and earlier wording stored by the backend
const lastPhotoIndex = computed(() =>
  messages.value.map((m) => PHOTO_MESSAGES.includes(m.body)).lastIndexOf(true),
)
const steps = ['Accept', 'Fix it', 'Photo check']
const step = computed(() => {
  if (quest.value?.status === 'RESOLVED') return steps.length
  if (inspecting.value) return 2
  return quest.value?.status === 'WAITING_FOR_HERO' ? 0 : 1
})

const quickPrompts = ['Where exactly is it?', 'What do I need?', 'How do I fix it?']

const heroId = computed(() => auth.user?.id ?? null)
const canAct = computed(
  () => !!quest.value && !!heroId.value && heroId.value === quest.value.assigned_hero_id,
)
/** The quest was deleted (for example a demo reset) or reassigned while this page was open. */
const missing = ref(false)
const gone = computed(
  () => missing.value || (board.totalPoints !== null && !board.quests.some((q) => q.id === props.id)),
)
const fail = (e: unknown, text: string) => {
  if (e instanceof ApiError && (e.status === 404 || e.status === 403)) missing.value = true
  else error.value = text
}
const open = computed(() => quest.value && quest.value.status !== 'RESOLVED')
const hint = computed(() => {
  if (!quest.value) return ''
  if (!canAct.value) return 'This quest is assigned to another hero.'
  if (!open.value) return 'This quest is done.'
  return ''
})

async function scrollDown() {
  await nextTick()
  stream.value?.scrollTo({ top: stream.value.scrollHeight, behavior: 'smooth' })
}

async function load() {
  try {
    const detail = await fetchQuest(props.id)
    quest.value = detail
    messages.value = detail.messages
    error.value = ''
  } catch (e) {
    fail(e, 'Could not load this quest.')
  }
}

async function accept() {
  if (!quest.value || !heroId.value) return
  try {
    const updated = await claimQuest(quest.value.id)
    quest.value = { ...quest.value, status: updated.status }
  } catch (e) {
    fail(e, 'Could not accept the quest.')
  }
}

async function send(text: string) {
  const message = text.trim()
  if (!message || sending.value || !canAct.value || !open.value || !heroId.value) return
  sending.value = true
  error.value = ''
  draft.value = ''
  // Show the question right away; the server answer replaces the list.
  messages.value = [
    ...messages.value,
    { id: -1, quest_id: props.id, sender: 'HERO', body: message, created_at: '' },
  ]
  await scrollDown()
  try {
    messages.value = (await sendChat(props.id, message)).messages
  } catch (e) {
    messages.value = messages.value.slice(0, -1)
    draft.value = message
    fail(e, 'Message not sent. Please try again.')
  } finally {
    sending.value = false
    await scrollDown()
  }
}

const RATIONALE_KEY = 'maihelp.camera-rationale'
const askingCamera = ref(false)

/** Explain the permission before the system dialog appears (once, native app only). */
function choosePhoto() {
  if (sending.value || !canAct.value || !open.value) return
  if (Capacitor.isNativePlatform() && !localStorage.getItem(RATIONALE_KEY)) {
    askingCamera.value = true
    return
  }
  return takePhoto()
}

function confirmRationale() {
  localStorage.setItem(RATIONALE_KEY, '1')
  askingCamera.value = false
  return takePhoto()
}

async function takePhoto() {
  const image = await capturePhoto()
  if (!image) return
  photoError.value = ''
  preview.value = image
}

function discardPhoto() {
  preview.value = null
  photoError.value = ''
}

async function submitPhoto() {
  const image = preview.value
  if (!image || sending.value || !heroId.value) return
  preview.value = null
  photoError.value = ''
  error.value = ''
  sentPhoto.value = image
  sending.value = true
  inspecting.value = true
  try {
    let result
    try {
      result = await sendPhoto(props.id, image)
    } catch {
      // Keep the photo, so one tap sends it again.
      preview.value = image
      photoError.value = 'The photo did not arrive. Check the connection and send it again.'
      return
    }
    await load()
    if (result.verified) {
      victory.value = { points: result.points_awarded }
    }
  } finally {
    sending.value = false
    inspecting.value = false
    stream.value?.scrollTo({ top: 0, behavior: 'smooth' })
  }
}

let refresh: ReturnType<typeof setInterval> | undefined
onMounted(async () => {
  await load()
  // Fetch again until the AI has written the quest text.
  refresh = setInterval(() => {
    if (preparing.value) void load()
    else clearInterval(refresh)
  }, 1000)
})
onBeforeUnmount(() => clearInterval(refresh))
</script>

<template>
  <div class="mx-auto flex h-dvh max-w-md flex-col">
    <VictoryModal
      v-if="victory"
      :points="victory.points"
      @close="router.push('/')"
    />
    <PermissionRationale
      v-if="askingCamera"
      title="Why we need the camera"
      text="mAIhelp uses the camera only to take the proof photo for this quest. You see the photo and confirm it before anything is sent. Nothing is recorded in the background."
      @ok="confirmRationale"
      @cancel="askingCamera = false"
    />
    <PhotoReview
      v-if="preview"
      :image="preview"
      :criteria="quest?.verification_criteria ?? null"
      :error="photoError"
      @send="submitPhoto"
      @retake="choosePhoto"
      @cancel="discardPhoto"
    />

    <header class="border-b border-line bg-surface pt-safe">
      <div class="flex items-center gap-1 pr-2 pl-1">
        <RouterLink to="/" class="flex h-12 w-12 items-center justify-center" aria-label="Back to quests">
          <AppIcon name="back" />
        </RouterLink>
        <p class="flex-1 text-xl font-bold">m<span class="text-accent">AI</span>help</p>
        <ThemeToggle />
      </div>
      <ol v-if="quest" class="flex gap-2 px-4 pb-3" aria-label="Progress">
        <li
          v-for="(label, i) in steps"
          :key="label"
          class="flex-1 text-xs"
          :class="i <= step ? 'font-bold' : 'text-muted'"
          :aria-current="i === step ? 'step' : undefined"
        >
          <span class="mb-1 block h-1.5 rounded-full" :class="i <= step ? 'bg-accent' : 'bg-line'" />
          {{ label }}
        </li>
      </ol>
    </header>

    <div ref="stream" class="flex-1 space-y-4 overflow-y-auto p-4">
      <template v-if="quest">
        <section class="card overflow-hidden">
          <p class="flex justify-between gap-3 px-4 py-2 text-sm font-bold" :class="open ? priority(quest).band : 'bg-ok-tint text-ok'">
            <span>{{ open ? priority(quest).label : 'Done' }}</span>
            <span class="tabular-nums">+{{ quest.bounty_points }} pts</span>
          </p>
          <div class="p-4">
            <p class="text-sm text-muted">Go to</p>
            <p class="text-2xl font-bold leading-tight">{{ quest.location_hint ?? quest.source_system }}</p>
            <h1 class="mt-1">{{ quest.quest_title ?? quest.raw_error }}</h1>
            <template v-if="quest.verification_criteria">
              <p class="mt-4 border-t border-line pt-3 text-sm text-muted">Done when</p>
              <p class="text-lg leading-snug">{{ quest.verification_criteria }}</p>
            </template>
            <details class="mt-2">
              <summary class="cursor-pointer py-3 text-sm text-muted underline underline-offset-4">Original system message</summary>
              <p class="text-sm text-muted">{{ quest.source_system }}: {{ quest.raw_error }}</p>
            </details>
          </div>
        </section>

        <section v-if="rejection" class="rounded-xl bg-danger-tint p-4" role="alert">
          <p class="font-bold text-danger">Photo rejected</p>
          <div class="mt-2 flex gap-3">
            <img v-if="sentPhoto" :src="`data:image/jpeg;base64,${sentPhoto}`" alt="The rejected photo" class="h-20 w-20 rounded-lg object-cover" />
            <p class="flex-1 text-sm">{{ rejection }}</p>
          </div>
          <p class="mt-2 text-sm">Tip: get closer, use more light, and keep the whole item in the frame.</p>
          <p class="mt-1 text-xs text-muted">Checked by an AI, which can be wrong. If you are sure the problem is fixed, ask the AI Princess or contact the Guild Master.</p>
        </section>

        <section class="space-y-3" aria-live="polite">
          <h2 class="text-sm font-bold text-muted">Need help? Ask the AI Princess (automated)</h2>
          <p v-if="quest.princess_message" class="card mr-10 px-4 py-2.5 text-sm">{{ quest.princess_message }}</p>
          <template v-for="(m, i) in messages" :key="m.id > 0 ? m.id : `pending-${i}`">
            <p v-if="m.sender === 'HERO'" class="ml-10 whitespace-pre-wrap rounded-xl bg-accent px-4 py-2.5 text-sm text-white">
              {{ PHOTO_MESSAGES.includes(m.body) ? 'Proof photo sent' : m.body }}
            </p>
            <p v-else-if="m.sender === 'SYSTEM'" class="text-center text-xs text-muted">{{ m.body }}</p>
            <p v-else class="card mr-10 whitespace-pre-wrap px-4 py-2.5 text-sm">{{ m.body }}</p>
          </template>
          <p v-if="sending && !inspecting" class="animate-pulse text-sm text-muted">AI Princess is writing…</p>
          <template v-if="!hint">
            <div v-if="!messages.some((m) => m.sender === 'HERO')" class="flex flex-wrap gap-2">
              <button
                v-for="prompt in quickPrompts"
                :key="prompt"
                class="card min-h-12 px-4 text-sm disabled:opacity-40"
                :disabled="sending"
                @click="send(prompt)"
              >
                {{ prompt }}
              </button>
            </div>
            <form class="flex gap-2" @submit.prevent="send(draft)">
              <input
                v-model="draft"
                class="min-h-12 min-w-0 flex-1 rounded-xl border border-line bg-surface px-4 text-base"
                placeholder="Type a question"
                aria-label="Ask the AI Princess a question"
                maxlength="1000"
                :disabled="sending"
              />
              <button
                class="card flex h-12 w-12 shrink-0 items-center justify-center disabled:opacity-40"
                aria-label="Send question"
                :disabled="sending || !draft.trim()"
              >
                <AppIcon name="send" />
              </button>
            </form>
          </template>
        </section>
      </template>
    </div>

    <!-- Exactly one action at a time. -->
    <footer class="space-y-2 border-t border-line bg-surface px-4 pt-3 pb-safe">
      <p v-if="error" class="flex items-center justify-between gap-2 text-sm text-danger" role="alert">
        {{ error }}
        <button v-if="!quest" class="min-h-12 shrink-0 font-bold underline" @click="load">Try again</button>
      </p>
      <template v-if="gone">
        <p class="text-center text-sm">This quest no longer exists. It was removed or given to someone else.</p>
        <RouterLink to="/" class="btn btn-primary">Back to quests</RouterLink>
      </template>
      <p v-else-if="hint" class="py-3 text-center text-sm text-muted">{{ hint }}</p>
      <template v-else-if="quest">
        <p class="text-center text-sm text-muted">{{ nextStep }}</p>
        <button v-if="inspecting" class="btn btn-primary animate-pulse" disabled>Checking photo, about 20 s…</button>
        <button v-else-if="quest.status === 'WAITING_FOR_HERO'" class="btn btn-primary" :disabled="preparing" @click="accept">Accept quest</button>
        <button v-else class="btn btn-primary" :disabled="sending" @click="choosePhoto">
          <AppIcon name="camera" />
          {{ quest.status === 'NEEDS_RETRY' ? 'Send a new photo' : 'Submit proof photo' }}
        </button>
      </template>
    </footer>
  </div>
</template>
