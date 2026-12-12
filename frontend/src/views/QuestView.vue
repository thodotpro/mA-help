<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  claimQuest,
  fetchHeroes,
  fetchQuest,
  sendChat,
  sendPhoto,
  type Hero,
  type Message,
  type QuestDetail,
} from '@/api'
import VictoryModal from '@/components/VictoryModal.vue'
import { capturePhoto } from '@/camera'
import { useBoardStore } from '@/stores/board'

const props = defineProps<{ id: string }>()
const board = useBoardStore()
const router = useRouter()
const victory = ref<{ points: number; heroes: Hero[] } | null>(null)

const quest = ref<QuestDetail | null>(null)
const messages = ref<Message[]>([])
const draft = ref('')
const sending = ref(false)
const inspecting = ref(false)
const error = ref('')
const stream = ref<HTMLElement | null>(null)

const quickPrompts = ['Where exactly is it?', 'What do I need?', 'How do I fix it?']

const heroId = computed(() => board.heroId)
const canAct = computed(
  () => !!quest.value && !!heroId.value && heroId.value === quest.value.assigned_hero_id,
)
const open = computed(() => quest.value && quest.value.status !== 'RESOLVED')
const hint = computed(() => {
  if (!quest.value) return ''
  if (!heroId.value) return 'Pick a hero at the top of the board to chat.'
  if (!canAct.value) return 'This quest belongs to another hero.'
  if (!open.value) return 'This quest is resolved.'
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
    await scrollDown()
  } catch {
    error.value = 'Could not load this quest.'
  }
}

async function accept() {
  if (!quest.value || !heroId.value) return
  try {
    const updated = await claimQuest(quest.value.id, heroId.value)
    quest.value = { ...quest.value, status: updated.status }
  } catch {
    error.value = 'Could not accept the quest.'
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
    messages.value = (await sendChat(props.id, heroId.value, message)).messages
  } catch {
    messages.value = messages.value.slice(0, -1)
    draft.value = message
    error.value = 'Message not sent. Please try again.'
  } finally {
    sending.value = false
    await scrollDown()
  }
}

async function submitPhoto() {
  if (sending.value || !canAct.value || !open.value || !heroId.value) return
  const image = await capturePhoto()
  if (!image) return
  sending.value = true
  inspecting.value = true
  error.value = ''
  await scrollDown()
  try {
    const result = await sendPhoto(props.id, heroId.value, image)
    await load()
    if (result.verified) {
      victory.value = { points: result.points_awarded, heroes: await fetchHeroes() }
    }
  } catch {
    error.value = 'Photo not sent. Please try again.'
  } finally {
    sending.value = false
    inspecting.value = false
    await scrollDown()
  }
}

onMounted(load)
</script>

<template>
  <div class="mx-auto flex h-screen max-w-md flex-col">
    <VictoryModal
      v-if="victory && heroId"
      :points="victory.points"
      :heroes="victory.heroes"
      :hero-id="heroId"
      @close="router.push('/')"
    />
    <header class="border-b border-slate-800 bg-slate-900 p-3">
      <RouterLink to="/" class="text-xs text-slate-400">← Quest board</RouterLink>
      <template v-if="quest">
        <h1 class="mt-1 text-base font-bold text-amber-300">
          {{ quest.quest_title ?? quest.raw_error }}
        </h1>
        <p v-if="quest.location_hint" class="text-xs text-slate-400">📍 {{ quest.location_hint }}</p>
        <p v-if="quest.verification_criteria" class="mt-1 text-xs text-slate-300">
          ✔ Fix is done when: {{ quest.verification_criteria }}
        </p>
        <p class="mt-1 text-[11px] uppercase tracking-wide text-slate-500">
          {{ quest.status.replace(/_/g, ' ') }} · +{{ quest.bounty_points }} pts
        </p>
        <button
          v-if="quest.status === 'WAITING_FOR_HERO' && canAct"
          class="mt-2 w-full rounded-md bg-amber-400 py-2 text-sm font-bold text-slate-900"
          @click="accept"
        >
          Accept quest
        </button>
      </template>
    </header>

    <div ref="stream" class="flex-1 space-y-2 overflow-y-auto p-3" aria-live="polite">
      <div v-if="quest?.princess_message" class="flex">
        <p class="max-w-[85%] rounded-2xl rounded-tl-sm bg-slate-800 px-3 py-2 text-sm">
          👸 {{ quest.princess_message }}
        </p>
      </div>
      <div v-for="(m, i) in messages" :key="m.id > 0 ? m.id : `pending-${i}`" class="flex" :class="{ 'justify-end': m.sender === 'HERO' }">
        <p
          class="max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm"
          :class="m.sender === 'HERO' ? 'rounded-tr-sm bg-amber-400 text-slate-900' : 'rounded-tl-sm bg-slate-800'"
        >
          <template v-if="m.sender !== 'HERO'">👸 </template>{{ m.body }}
        </p>
      </div>
      <div v-if="inspecting" class="flex">
        <p class="max-w-[85%] animate-pulse rounded-2xl rounded-tl-sm bg-slate-800 px-3 py-2 text-sm italic">
          👸 AI Princess is inspecting your fix…
        </p>
      </div>
      <div v-else-if="sending" class="flex" aria-label="The princess is typing">
        <p class="flex gap-1 rounded-2xl rounded-tl-sm bg-slate-800 px-3 py-3">
          <span v-for="n in 3" :key="n" class="h-2 w-2 animate-bounce rounded-full bg-slate-400" :style="{ animationDelay: `${n * 120}ms` }" />
        </p>
      </div>
    </div>

    <footer class="space-y-2 border-t border-slate-800 bg-slate-900 p-3">
      <p v-if="error" class="text-xs text-red-300">{{ error }}</p>
      <p v-if="hint" class="text-xs text-slate-400">{{ hint }}</p>
      <template v-else>
        <div class="flex gap-2 overflow-x-auto">
          <button
            v-for="prompt in quickPrompts"
            :key="prompt"
            class="shrink-0 rounded-full border border-slate-600 px-3 py-1 text-xs text-slate-200 disabled:opacity-40"
            :disabled="sending"
            @click="send(prompt)"
          >
            {{ prompt }}
          </button>
        </div>
        <form class="flex gap-2" @submit.prevent="send(draft)">
          <input
            v-model="draft"
            class="min-w-0 flex-1 rounded-md bg-slate-800 px-3 py-2 text-sm"
            placeholder="Ask the princess…"
            maxlength="1000"
            :disabled="sending"
          />
          <button
            class="rounded-md bg-amber-400 px-4 text-sm font-bold text-slate-900 disabled:opacity-40"
            :disabled="sending || !draft.trim()"
          >
            Send
          </button>
        </form>
      </template>
      <button
        class="w-full rounded-md bg-emerald-600 py-3 text-sm font-bold text-white disabled:opacity-40"
        :disabled="sending || !canAct || !open"
        @click="submitPhoto"
      >
        📷 Submit Proof Photo (Foto?)
      </button>
    </footer>
  </div>
</template>
