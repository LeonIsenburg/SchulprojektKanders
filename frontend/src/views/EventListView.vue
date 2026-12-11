<template>
  <div class="flex min-h-dvh flex-col bg-ink text-bone">
    <div class="h-1.5 shrink-0 bg-flare"></div>

    <header class="shrink-0 px-6 pt-5 pb-8 lg:px-10">
      <div class="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
        <div>
          <p class="font-body text-xs tracking-[0.2em] text-ash uppercase">Kandern · Spielplan</p>
          <h1 class="mt-2 font-display text-[clamp(2rem,5.5vw,4.25rem)] leading-[0.9] uppercase">
            Veranstaltungen
          </h1>
        </div>

        <nav aria-label="Nach Art filtern" class="flex flex-wrap gap-2">
          <RouterLink
            v-for="option in filterOptions"
            :key="option.label"
            :to="{ query: option.type ? { typ: option.type } : {} }"
            replace
            :aria-current="option.active ? 'true' : undefined"
            class="border px-3 py-1.5 font-body text-xs font-semibold tracking-[0.2em] uppercase transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-flare"
            :class="
              option.active
                ? 'border-flare bg-flare text-ink'
                : 'border-bone/20 text-bone/75 hover:border-bone/60 hover:text-bone'
            "
          >
            {{ option.label }}
            <span class="ml-1 tabular-nums" :class="option.active ? 'text-ink/60' : 'text-ash'">
              {{ option.count }}
            </span>
          </RouterLink>
        </nav>
      </div>
    </header>

    <main class="flex-1 px-6 pb-14 lg:px-10">
      <p
        v-if="error"
        role="status"
        class="mb-6 border border-flare/60 px-4 py-3 font-body text-sm text-flare"
      >
        {{ error }} &ndash; neuer Versuch in wenigen Sekunden.
      </p>

      <RouterLink
        v-if="nextUp"
        :to="eventRoute(nextUp.id)"
        class="group grid gap-8 bg-flare p-6 text-ink transition-colors hover:bg-flare/90 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-flare sm:p-8 lg:grid-cols-[1fr_auto] lg:items-end lg:p-10"
        :class="introClass"
        :style="introStyle(nextUp)"
      >
        <div class="min-w-0">
          <p class="font-body text-xs font-semibold tracking-[0.2em] uppercase">
            Als Nächstes · {{ typeLabel(nextUp) }}
          </p>
          <h2
            class="mt-3 font-display text-[clamp(2.75rem,8vw,6.5rem)] leading-[0.85] break-words uppercase"
            :style="{ viewTransitionName: titleTransitionName(nextUp) }"
          >
            {{ titleOf(nextUp) }}
          </h2>
          <dl class="mt-6 grid grid-cols-2 gap-x-8 gap-y-3 font-body text-sm sm:flex sm:flex-wrap">
            <div v-for="fact in heroFacts" :key="fact.label">
              <dt class="text-[0.65rem] font-semibold tracking-[0.2em] text-ink/60 uppercase">
                {{ fact.label }}
              </dt>
              <dd class="font-semibold">{{ fact.value }}</dd>
            </div>
          </dl>
        </div>

        <div class="flex items-end justify-between gap-6 lg:flex-col lg:items-end lg:text-right">
          <div>
            <p class="font-display text-[clamp(4rem,11vw,9rem)] leading-[0.8] tabular-nums">
              {{ countdownOf(nextUp, today).value }}
            </p>
            <p class="mt-3 font-body text-xs font-semibold tracking-[0.2em] uppercase">
              {{ countdownOf(nextUp, today).unit }}
            </p>
          </div>
          <span
            aria-hidden="true"
            class="font-display text-5xl leading-none transition-transform duration-300 group-hover:translate-x-2"
          >
            &rarr;
          </span>
        </div>
      </RouterLink>

      <section v-if="laterGroups.length" class="mt-14">
        <h2 class="flex items-baseline gap-2 font-display text-xl uppercase">
          <span class="text-sm text-flare">01</span> Weitere Termine
        </h2>
        <div v-for="group in laterGroups" :key="group.key" class="mt-4">
          <h3
            class="sticky top-0 z-10 border-b border-bone/20 bg-ink/90 py-2 font-body text-xs font-semibold tracking-[0.2em] text-ash uppercase backdrop-blur-sm"
          >
            {{ group.label }}
          </h3>
          <ul>
            <EventRow
              v-for="event in group.events"
              :key="event.id"
              :event="event"
              :today="today"
              :class="introClass"
              :style="introStyle(event)"
            />
          </ul>
        </div>
      </section>

      <section v-if="pastEvents.length" class="mt-14">
        <h2 class="flex items-baseline gap-2 font-display text-xl uppercase">
          <span class="text-sm text-flare">{{ laterGroups.length ? '02' : '01' }}</span>
          Vergangen
        </h2>
        <ul class="mt-4 border-t border-bone/20">
          <EventRow
            v-for="event in pastEvents"
            :key="event.id"
            :event="event"
            :today="today"
            :class="introClass"
            :style="introStyle(event)"
          />
        </ul>
      </section>

      <div v-if="!loaded" class="py-24 text-center">
        <p class="font-display text-3xl uppercase">Lädt …</p>
      </div>

      <div v-else-if="!allEvents.length" class="py-24 text-center">
        <p class="font-display text-3xl uppercase">Noch keine Veranstaltungen</p>
        <p class="mt-2 font-body text-sm text-ash">
          Flyer im Analyser auswerten und „Ans Backend senden“ &ndash; neue Termine erscheinen hier
          automatisch.
        </p>
      </div>

      <div v-else-if="!filteredEvents.length" class="py-24 text-center">
        <p class="font-display text-3xl uppercase">Keine Termine</p>
        <p class="mt-2 font-body text-sm text-ash">
          In dieser Kategorie ist gerade nichts geplant.
        </p>
        <RouterLink
          :to="{ query: {} }"
          replace
          class="mt-6 inline-block font-body text-xs tracking-[0.2em] text-flare uppercase transition-colors hover:text-bone"
        >
          Alle anzeigen
        </RouterLink>
      </div>
    </main>

    <footer class="shrink-0 border-t border-dashed border-bone/30 px-6 py-4 lg:px-10">
      <div
        class="flex flex-wrap justify-between gap-x-8 gap-y-2 font-body text-xs tracking-[0.2em] text-ash uppercase"
      >
        <p>{{ upcoming.length }} kommende Termine</p>
        <p>Alle Angaben ohne Gewähr</p>
      </div>
    </footer>
  </div>
</template>

<script lang="ts">
let introPlayed = false
</script>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import EventRow from '@/components/EventRow.vue'
import { useEvents } from '@/data/events'
import { eventRoute, titleTransitionName } from '@/router'
import { EVENT_TYPES, type Event, type EventType } from '@/types/event'
import {
  countdownOf,
  fallback,
  isPast,
  lineupOf,
  monthOf,
  plainTime,
  posterDate,
  priceLabelOf,
  startOf,
  startOfToday,
  titleOf,
  typeLabel,
  venueOf,
} from '@/utils/eventFormat'

const TYPE_LABELS: Record<EventType, string> = {
  CONCERT: 'Konzerte',
  PARTY: 'Partys',
  FESTIVAL: 'Festivals',
  TOUR: 'Touren',
  OTHER: 'Sonstige',
}

const route = useRoute()
const today = startOfToday()
const { events: allEvents, loaded, error } = useEvents()

const playIntro = !introPlayed
introPlayed = true

document.title = 'Veranstaltungen · Kanders Events'

const activeType = computed(() => EVENT_TYPES.find((type) => type === route.query.typ) ?? null)

const filterOptions = computed(() => [
  { label: 'Alle', type: null, count: allEvents.value.length, active: activeType.value === null },
  ...EVENT_TYPES.map((type) => ({
    label: TYPE_LABELS[type],
    type,
    count: allEvents.value.filter((event) => event.type === type).length,
    active: activeType.value === type,
  })).filter((option) => option.count > 0 || option.active),
])

const filteredEvents = computed(() =>
  activeType.value
    ? allEvents.value.filter((event) => event.type === activeType.value)
    : allEvents.value,
)

const upcoming = computed(() => filteredEvents.value.filter((event) => !isPast(event, today)))
const nextUp = computed(() => upcoming.value[0] ?? null)
const pastEvents = computed(() =>
  filteredEvents.value.filter((event) => isPast(event, today)).reverse(),
)

const laterGroups = computed(() => {
  const groups: { key: string; label: string; events: Event[] }[] = []
  for (const event of upcoming.value.slice(1)) {
    const month = monthOf(startOf(event))
    const current = groups.at(-1)
    if (current?.key === month.key) current.events.push(event)
    else groups.push({ ...month, events: [event] })
  }
  return groups
})

const heroFacts = computed(() => {
  const event = nextUp.value
  if (!event) return []
  return [
    { label: 'Datum', value: posterDate(event) },
    { label: 'Beginn', value: plainTime(startOf(event)) },
    { label: 'Ort', value: fallback(venueOf(event)) },
    { label: 'Eintritt', value: priceLabelOf(event) },
    { label: 'Line-up', value: lineupOf(event) },
  ]
})

const displayOrder = computed(
  () => new Map([...upcoming.value, ...pastEvents.value].map((event, index) => [event.id, index])),
)

const introClass = playIntro ? 'animate-rise motion-reduce:animate-none' : ''

function introStyle(event: Event) {
  if (!playIntro) return undefined
  const index = Math.min(displayOrder.value.get(event.id) ?? 0, 8)
  return { animationDelay: `${index * 70}ms` }
}
</script>
