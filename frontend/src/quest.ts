import type { Hero, Quest } from '@/api'

/** Plain-language status, so nobody has to decode the workflow state names. */
export function statusLabel(status: string): string {
  const labels: Record<string, string> = {
    WAITING_FOR_HERO: 'Not accepted yet',
    IN_PROGRESS: 'In progress',
    VERIFYING: 'Checking photo',
    NEEDS_RETRY: 'Photo rejected',
    RESOLVED: 'Done',
    ESCALATED: 'Needs an admin',
  }
  return labels[status] ?? status.replace(/_/g, ' ').toLowerCase()
}

export function priority(quest: Quest): { label: string; band: string; dot: string } {
  if (quest.bounty_points >= 150) return { label: 'Urgent', band: 'bg-danger-tint text-danger', dot: 'bg-danger' }
  if (quest.bounty_points >= 75) return { label: 'High priority', band: 'bg-warn-tint text-warn', dot: 'bg-warn' }
  return { label: 'Normal', band: 'bg-line text-ink', dot: 'bg-muted' }
}

/** "Alex (Volt Mage)" -> "Alex"; the class is shown separately. */
export const shortName = (hero: Hero) => hero.display_name.replace(/\s*\(.*\)$/, '')
