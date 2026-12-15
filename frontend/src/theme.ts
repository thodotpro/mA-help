import { ref } from 'vue'

const STORAGE_KEY = 'maihelp.theme'
const systemDark = window.matchMedia('(prefers-color-scheme: dark)')
const saved = localStorage.getItem(STORAGE_KEY)

/** Follows the system until the hero picks a mode with the button. */
export const dark = ref(saved ? saved === 'dark' : systemDark.matches)

function apply() {
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
}

export function toggleTheme() {
  dark.value = !dark.value
  localStorage.setItem(STORAGE_KEY, dark.value ? 'dark' : 'light')
  apply()
}

systemDark.addEventListener('change', (event) => {
  if (localStorage.getItem(STORAGE_KEY)) return
  dark.value = event.matches
  apply()
})

apply()
