<script setup lang="ts">
import UserAvatar from '@/components/UserAvatar.vue'
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import {
  assignQuest,
  createDemoQuest,
  fetchConfig,
  createEmployee,
  createKnowledge,
  fetchAudit,
  fetchHeroes,
  fetchKnowledge,
  fetchLedger,
  fetchSettings,
  resetDemo,
  saveSettings,
  updateEmployee,
  updateKnowledge,
  type AuditEntry,
  type Hero,
  type KnowledgeEntry,
  type LeaderboardMode,
  type LedgerEntry,
  type Role,
  type Skill,
} from '@/api'
import AppHeader from '@/components/AppHeader.vue'
import { priority, statusLabel } from '@/quest'
import { useBoardStore } from '@/stores/board'

type Tab = 'quests' | 'people' | 'knowledge' | 'points' | 'audit'
const TABS: { id: Tab; label: string }[] = [
  { id: 'quests', label: 'Quests' },
  { id: 'people', label: 'People & skills' },
  { id: 'knowledge', label: 'Site knowledge' },
  { id: 'points', label: 'Points & ranking' },
  { id: 'audit', label: 'Audit log' },
]
const SKILLS: { id: Skill; label: string }[] = [
  { id: 'electrician', label: 'Electrics' },
  { id: 'network_ops', label: 'Network' },
  { id: 'authorized_signer', label: 'Signing authority' },
  { id: 'general', label: 'General' },
]
const CATEGORIES = ['ELECTRICAL', 'NETWORK', 'SIGNATURE', 'GENERAL']
const SCENARIOS = [
  { label: 'Tripped breaker', source_system: 'Warehouse-ERP', raw_error: 'Power lost on Packaging Line 2 controller. Possible tripped breaker in Panel C.', location_hint: 'Packaging Line 2, Panel C' },
  { label: 'Ethernet cable', source_system: 'Office-NetMonitor', raw_error: 'Ethernet link down on Switch 4B, Port 4. ERP sync stalled.', location_hint: 'Server Room 2B, Rack 1' },
  { label: 'Wet-ink signature', source_system: 'Invoice-Bot', raw_error: 'Invoice #9041 requires physical wet-ink signature from authorized officer.', location_hint: 'Main Office' },
]
const LEADERBOARD_OPTIONS: { id: LeaderboardMode; label: string; help: string }[] = [
  { id: 'off', label: 'Off', help: 'Nobody sees a ranking.' },
  { id: 'anonymous', label: 'Anonymous', help: 'Everyone sees only their own name.' },
  { id: 'named', label: 'With names', help: 'Needs the works agreement.' },
]

const board = useBoardStore()
const tab = ref<Tab>('quests')
const people = ref<Hero[]>([])
const knowledge = ref<KnowledgeEntry[]>([])
const ledger = ref<LedgerEntry[]>([])
const audit = ref<AuditEntry[]>([])
const mode = ref<LeaderboardMode>('anonymous')
const notice = ref('')
const busy = ref(false)

const nameOf = (id: string | null) =>
  people.value.find((p) => p.id === id)?.display_name.replace(/\s*\(.*\)$/, '') ?? '–'

async function run(action: () => Promise<unknown>, done: string) {
  busy.value = true
  try {
    await action()
    notice.value = done
  } catch {
    notice.value = 'That did not work. Please try again.'
  } finally {
    busy.value = false
  }
}

async function loadTab() {
  try {
    if (tab.value === 'people' || tab.value === 'quests') people.value = await fetchHeroes()
    if (tab.value === 'knowledge') knowledge.value = await fetchKnowledge()
    if (tab.value === 'points') {
      ;[ledger.value, mode.value] = await Promise.all([fetchLedger(), fetchSettings().then((s) => s.leaderboard_mode)])
      people.value = await fetchHeroes()
    }
    if (tab.value === 'audit') audit.value = await fetchAudit()
  } catch {
    notice.value = 'Could not load this page.'
  }
}
function open(next: Tab) {
  tab.value = next
  notice.value = ''
  void loadTab()
}

// --- quests
const SKILL_BY_CATEGORY: Record<string, Skill> = {
  ELECTRICAL: 'electrician',
  NETWORK: 'network_ops',
  SIGNATURE: 'authorized_signer',
  GENERAL: 'general',
}
/** Quests nobody could take: no qualified person is free, or the AI was unsure. */
const escalated = computed(() =>
  board.quests.filter((q) => q.status === 'ESCALATED').sort((a, b) => b.bounty_points - a.bounty_points),
)
const skillLabel = (q: { error_category: string | null }) =>
  SKILLS.find((s) => s.id === SKILL_BY_CATEGORY[q.error_category ?? 'GENERAL'])?.label ?? 'General'
/** Only people with the required skill may be picked; admins never take quests. */
const qualified = (q: { error_category: string | null }) =>
  people.value.filter((p) => p.role !== 'admin' && p.skills.includes(SKILL_BY_CATEGORY[q.error_category ?? 'GENERAL']!))
const pick = reactive<Record<string, string>>({})
const assign = (questId: string) =>
  run(async () => { await assignQuest(questId, pick[questId]!); await loadTab() }, `Quest assigned to ${nameOf(pick[questId] ?? null)}.`)
const counts = computed(() => ({
  open: board.quests.filter((q) => q.status !== 'RESOLVED').length,
  done: board.quests.filter((q) => q.status === 'RESOLVED').length,
}))
const demoMode = ref(false)
void fetchConfig().then((c) => (demoMode.value = c.demo_mode)).catch(() => {})

const trigger = (s: (typeof SCENARIOS)[number]) =>
  run(() => createDemoQuest({ source_system: s.source_system, raw_error: s.raw_error, location_hint: s.location_hint }), `“${s.label}” reported as the connected system.`)
const reset = () => {
  if (confirm('Delete all quests and set all points to 0?'))
    void run(async () => { await resetDemo(); await loadTab() }, 'Demo data cleared.')
}

// --- people
async function toggleSkill(person: Hero, skill: Skill) {
  const skills = (person.skills.includes(skill) ? person.skills.filter((s) => s !== skill) : [...person.skills, skill]) as Skill[]
  await run(async () => { await updateEmployee(person.id, { skills }); await loadTab() }, `Skills of ${nameOf(person.id)} saved.`)
}
const setRole = (person: Hero, role: Role) =>
  run(async () => { await updateEmployee(person.id, { role }); await loadTab() }, `Role of ${nameOf(person.id)} saved.`)
const setAvailable = (person: Hero, is_available: boolean) =>
  run(async () => { await updateEmployee(person.id, { is_available }); await loadTab() }, `Availability of ${nameOf(person.id)} saved.`)
const newPerson = reactive({ id: '', display_name: '', role: 'hero' as Role })
const addPerson = () =>
  run(async () => {
    await createEmployee({ ...newPerson, skills: ['general'] })
    newPerson.id = newPerson.display_name = ''
    await loadTab()
  }, 'Employee created. Set their skills in the list.')

// --- site knowledge
const newEntry = reactive({ category: 'GENERAL', location_key: '', instructions: '' })
const edits = reactive<Record<number, string>>({})
const addEntry = () =>
  run(async () => {
    await createKnowledge({ ...newEntry })
    newEntry.location_key = newEntry.instructions = ''
    await loadTab()
  }, 'Entry added. It applies to new questions right away.')
const saveEntry = (entry: KnowledgeEntry) =>
  run(async () => { await updateKnowledge(entry.id, { instructions: edits[entry.id] ?? entry.instructions }); await loadTab() }, 'Entry saved.')
const setActive = (entry: KnowledgeEntry, is_active: boolean) =>
  run(async () => { await updateKnowledge(entry.id, { is_active }); await loadTab() }, is_active ? 'Entry activated.' : 'Entry deactivated.')

// --- points
const setMode = (next: LeaderboardMode) =>
  run(async () => { await saveSettings(next); mode.value = next }, 'Ranking setting saved.')

const poll = setInterval(() => { if (tab.value === 'quests') void loadTab() }, 5000)
onMounted(() => { void loadTab() })
onBeforeUnmount(() => clearInterval(poll))
</script>

<template>
  <AppHeader wide />
  <main class="mx-auto max-w-5xl space-y-5 p-4 pb-safe">
    <nav class="flex flex-wrap gap-1 rounded-xl bg-surface p-1 border border-line" aria-label="Admin sections">
      <button
        v-for="t in TABS"
        :key="t.id"
        class="min-h-12 flex-1 rounded-lg px-3 text-sm font-medium"
        :class="tab === t.id ? 'bg-page font-bold' : 'text-muted'"
        :aria-pressed="tab === t.id"
        @click="open(t.id)"
      >
        {{ t.label }}<span v-if="t.id === 'quests' && escalated.length" class="ml-1 rounded-full bg-danger px-2 py-0.5 text-xs font-bold text-white">{{ escalated.length }}</span>
      </button>
    </nav>
    <p v-if="notice" class="rounded-xl bg-ok-tint px-4 py-3 text-sm text-ok" role="status">{{ notice }}</p>

    <!-- Quests -->
    <template v-if="tab === 'quests'">
      <section v-if="escalated.length" class="space-y-3" aria-label="Needs your attention">
        <h2 class="font-bold text-danger">Needs your attention</h2>
        <article v-for="q in escalated" :key="q.id" class="card overflow-hidden">
          <p class="flex justify-between px-4 py-2 text-sm font-bold" :class="priority(q).band">
            <span>{{ priority(q).label }}</span><span>{{ skillLabel(q) }}</span>
          </p>
          <div class="space-y-2 p-4">
            <p class="font-bold">{{ q.quest_title ?? q.raw_error }}</p>
            <p class="text-sm text-muted">{{ q.location_hint ?? q.source_system }} · {{ q.source_system }}</p>
            <p class="text-sm">{{ q.escalation_reason }}</p>
            <div class="flex flex-wrap items-center gap-2">
              <select :value="pick[q.id] ?? ''" @change="pick[q.id] = ($event.target as HTMLSelectElement).value" class="min-h-12 min-w-0 flex-1 rounded-lg border border-line bg-surface px-2" :aria-label="`Assign ${q.quest_title ?? 'quest'} to`">
                <option value="" disabled>Choose a person with {{ skillLabel(q) }}</option>
                <option v-for="p in qualified(q)" :key="p.id" :value="p.id">{{ nameOf(p.id) }}{{ p.is_available ? '' : ' (off duty)' }}</option>
              </select>
              <button class="btn btn-primary !w-auto" :disabled="busy || !pick[q.id]" @click="assign(q.id)">Assign</button>
            </div>
            <p v-if="!qualified(q).length" class="text-sm text-danger">Nobody has this skill yet. Add it under People &amp; skills.</p>
          </div>
        </article>
      </section>
      <section v-if="demoMode" class="card space-y-3 p-4">
        <h2 class="font-bold">Demo simulator: connected system</h2>
        <p class="text-sm text-muted">
          In real operation nobody creates quests by hand. The building or monitoring system reports a blocker
          through the interface, and the AI turns it into a quest. These buttons only simulate that for the demo.
        </p>
        <div class="flex flex-wrap gap-2">
          <button v-for="s in SCENARIOS" :key="s.label" class="btn btn-secondary !w-auto !min-h-12" :disabled="busy" @click="trigger(s)">{{ s.label }}</button>
          <button class="btn btn-secondary !w-auto !min-h-12 text-danger" :disabled="busy" @click="reset">Clear demo data</button>
        </div>
        <p class="text-sm text-muted">Classification by the local model takes a few seconds. {{ counts.open }} open, {{ counts.done }} done.</p>
      </section>
      <p v-if="board.offline" class="rounded-xl bg-danger-tint px-4 py-3 text-sm text-danger" role="status">No connection to the server.</p>
      <div class="card overflow-x-auto">
        <table class="w-full text-left text-sm">
          <thead class="text-muted"><tr><th class="p-3">Location</th><th class="p-3">Quest</th><th class="p-3">Assigned to</th><th class="p-3">Status</th><th class="p-3 text-right">Points</th></tr></thead>
          <tbody>
            <tr v-for="q in board.quests" :key="q.id" class="border-t border-line align-top">
              <td class="p-3 font-medium">{{ q.location_hint ?? q.source_system }}</td>
              <td class="p-3">{{ q.quest_title ?? q.raw_error }}<span class="block text-xs text-muted">{{ q.error_category }} · {{ q.source_system }}</span></td>
              <td class="p-3">{{ nameOf(q.assigned_hero_id) }}</td>
              <td class="p-3">{{ statusLabel(q.status) }}</td>
              <td class="p-3 text-right tabular-nums">{{ q.bounty_points }}</td>
            </tr>
            <tr v-if="!board.quests.length"><td colspan="5" class="p-6 text-center text-muted">No quests yet.</td></tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- People -->
    <template v-else-if="tab === 'people'">
      <p class="text-sm text-muted">Skills decide who gets which quest. The RPG class follows from the skills. Every change is logged.</p>
      <ul class="space-y-3">
        <li v-for="p in people" :key="p.id" class="card space-y-3 p-4">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <p class="flex items-center gap-2 font-bold"><UserAvatar :src="p.avatar" :name="p.display_name" size="sm" /> {{ p.display_name.replace(/\s*\(.*\)$/, '') }} <span class="font-normal text-muted">· {{ p.rpg_class }} · {{ p.total_points }} pts</span></p>
            <div class="flex items-center gap-3">
              <label class="flex items-center gap-2 text-sm">Role
                <select class="min-h-12 rounded-lg border border-line bg-surface px-2" :value="p.role" :disabled="busy" @change="setRole(p, ($event.target as HTMLSelectElement).value as Role)">
                  <option value="hero">Employee</option><option value="signer">Signing authority</option><option value="admin">Admin</option>
                </select>
              </label>
              <label class="flex min-h-12 items-center gap-2 text-sm"><input type="checkbox" class="h-5 w-5" :checked="p.is_available" :disabled="busy" @change="setAvailable(p, ($event.target as HTMLInputElement).checked)" /> Available</label>
            </div>
          </div>
          <div class="flex flex-wrap gap-2" role="group" :aria-label="`Skills of ${p.display_name}`">
            <button v-for="s in SKILLS" :key="s.id" class="min-h-12 rounded-full border px-4 text-sm" :class="p.skills.includes(s.id) ? 'border-accent bg-accent text-white' : 'border-line text-muted'" :aria-pressed="p.skills.includes(s.id)" :disabled="busy" @click="toggleSkill(p, s.id)">{{ s.label }}</button>
          </div>
        </li>
      </ul>
      <form class="card grid gap-3 p-4 sm:grid-cols-4" @submit.prevent="addPerson">
        <h2 class="font-bold sm:col-span-4">Add employee</h2>
        <input v-model="newPerson.id" class="min-h-12 rounded-xl border border-line bg-surface px-4" placeholder="Id, e.g. hero_sam" pattern="[a-z0-9_]{3,30}" required aria-label="User id" />
        <input v-model="newPerson.display_name" class="min-h-12 rounded-xl border border-line bg-surface px-4" placeholder="Name" required aria-label="Name" />
        <select v-model="newPerson.role" class="min-h-12 rounded-xl border border-line bg-surface px-3" aria-label="Role"><option value="hero">Employee</option><option value="signer">Signing authority</option><option value="admin">Admin</option></select>
        <button class="btn btn-primary !min-h-12" :disabled="busy">Add</button>
      </form>
    </template>

    <!-- Site knowledge -->
    <template v-else-if="tab === 'knowledge'">
      <p class="text-sm text-muted">The AI Princess answers questions only from these entries. Changes apply to the next question.</p>
      <ul class="space-y-3">
        <li v-for="k in knowledge" :key="k.id" class="card space-y-2 p-4" :class="{ 'opacity-60': !k.is_active }">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <p class="font-bold">{{ k.location_key }} <span class="font-normal text-muted">· {{ k.category }}<template v-if="!k.is_active"> · inactive</template></span></p>
            <button class="min-h-12 px-3 text-sm font-medium underline" :disabled="busy" @click="setActive(k, !k.is_active)">{{ k.is_active ? 'Deactivate' : 'Activate' }}</button>
          </div>
          <textarea v-model="edits[k.id]" class="min-h-24 w-full rounded-xl border border-line bg-surface p-3 text-sm" :placeholder="k.instructions" :aria-label="`Instructions for ${k.location_key}`" @focus="edits[k.id] ??= k.instructions"></textarea>
          <button v-if="edits[k.id] !== undefined && edits[k.id] !== k.instructions" class="btn btn-primary !min-h-12 !w-auto" :disabled="busy" @click="saveEntry(k)">Save</button>
        </li>
      </ul>
      <form class="card grid gap-3 p-4" @submit.prevent="addEntry">
        <h2 class="font-bold">New entry</h2>
        <div class="grid gap-3 sm:grid-cols-2">
          <input v-model="newEntry.location_key" class="min-h-12 rounded-xl border border-line bg-surface px-4" placeholder="Place, e.g. Server Room 3A" required aria-label="Place" />
          <select v-model="newEntry.category" class="min-h-12 rounded-xl border border-line bg-surface px-3" aria-label="Category"><option v-for="c in CATEGORIES" :key="c">{{ c }}</option></select>
        </div>
        <textarea v-model="newEntry.instructions" class="min-h-24 rounded-xl border border-line bg-surface p-3 text-sm" placeholder="Where things are and what to do" required aria-label="Instructions"></textarea>
        <button class="btn btn-primary !min-h-12 !w-auto" :disabled="busy">Add entry</button>
      </form>
    </template>

    <!-- Points -->
    <template v-else-if="tab === 'points'">
      <section class="card space-y-3 p-4">
        <h2 class="font-bold">Ranking for employees</h2>
        <p class="text-sm text-muted">A ranking can count as performance monitoring. Anonymous or off is the safe default until the works council has agreed.</p>
        <div class="flex flex-wrap gap-2" role="group" aria-label="Ranking mode">
          <button v-for="o in LEADERBOARD_OPTIONS" :key="o.id" class="min-h-12 rounded-xl border px-4 text-left text-sm" :class="mode === o.id ? 'border-accent bg-page font-bold' : 'border-line text-muted'" :aria-pressed="mode === o.id" :disabled="busy" @click="setMode(o.id)">
            {{ o.label }}<span class="block text-xs font-normal">{{ o.help }}</span>
          </button>
        </div>
        <RouterLink to="/ranking" class="text-sm underline">See the ranking as employees see it</RouterLink>
      </section>
      <section>
        <h2 class="mb-2 font-bold">Points ledger <span class="text-sm font-normal text-muted">(append-only)</span></h2>
        <div class="card overflow-x-auto">
          <table class="w-full text-left text-sm">
            <thead class="text-muted"><tr><th class="p-3">When</th><th class="p-3">Employee</th><th class="p-3">Quest</th><th class="p-3 text-right">Points</th></tr></thead>
            <tbody>
              <tr v-for="e in ledger" :key="e.id" class="border-t border-line"><td class="p-3">{{ e.created_at }}</td><td class="p-3">{{ e.hero_name }}</td><td class="p-3">{{ e.quest_title }}</td><td class="p-3 text-right tabular-nums">+{{ e.delta_points }}</td></tr>
              <tr v-if="!ledger.length"><td colspan="4" class="p-6 text-center text-muted">No bookings yet.</td></tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <!-- Audit -->
    <template v-else>
      <p class="text-sm text-muted">Who changed what, newest first.</p>
      <div class="card overflow-x-auto">
        <table class="w-full text-left text-sm">
          <thead class="text-muted"><tr><th class="p-3">When</th><th class="p-3">Who</th><th class="p-3">Action</th><th class="p-3">Target</th><th class="p-3">Detail</th></tr></thead>
          <tbody>
            <tr v-for="a in audit" :key="a.id" class="border-t border-line align-top"><td class="p-3 whitespace-nowrap">{{ a.created_at }}</td><td class="p-3">{{ nameOf(a.actor_id) }}</td><td class="p-3">{{ a.action.replace(/_/g, ' ') }}</td><td class="p-3">{{ a.target }}</td><td class="p-3 break-all font-mono text-xs">{{ JSON.stringify(a.detail) }}</td></tr>
            <tr v-if="!audit.length"><td colspan="5" class="p-6 text-center text-muted">Nothing logged yet.</td></tr>
          </tbody>
        </table>
      </div>
    </template>
  </main>
</template>
