import { computed, readonly, ref } from 'vue'
import type { Event } from '@/types/event'

const REFRESH_MS = 10_000

const events = ref<Event[]>([])
const loaded = ref(false)
const error = ref<string | null>(null)
let started = false

async function refresh() {
  try {
    const response = await fetch('/api/events', { headers: { Accept: 'application/json' } })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    events.value = await response.json()
    error.value = null
  } catch (cause) {
    // Bereits geladene Daten bleiben bei einem kurzen Ausfall sichtbar.
    error.value = `Backend nicht erreichbar (${cause instanceof Error ? cause.message : cause})`
  } finally {
    loaded.value = true
  }
}

function start() {
  if (started) return
  started = true
  refresh()
  // Neue Events (z. B. aus dem Flyer-Analyser) erscheinen ohne Neuladen der Seite.
  setInterval(() => {
    if (document.visibilityState === 'visible') refresh()
  }, REFRESH_MS)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') refresh()
  })
}

export function useEvents() {
  start()
  return {
    // Das Backend liefert bereits nach erstem Termin sortiert.
    events: computed(() => events.value),
    loaded: readonly(loaded),
    error: readonly(error),
  }
}
