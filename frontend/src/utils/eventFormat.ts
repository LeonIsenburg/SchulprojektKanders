import type { Event, EventDate, EventStatus, EventType, Location, Member } from '@/types/event'

export const EMPTY = '—'

export const TYPE_LABELS: Record<EventType, string> = {
  CONCERT: 'Konzert',
  PARTY: 'Party',
  FESTIVAL: 'Festival',
  TOUR: 'Tour',
  OTHER: 'Sonstiges',
}

export const STATUS_LABELS: Record<EventStatus, string> = {
  PLANNED: 'Geplant',
  SOLD_OUT: 'Ausverkauft',
  CANCELLED: 'Abgesagt',
  FINISHED: 'Beendet',
}

export function typeLabel(event: Event): string {
  return TYPE_LABELS[event.type] ?? event.type
}

export function titleOf(event: Event): string {
  return event.name
}

export function datesOf(event: Event): EventDate[] {
  return [...event.dates].sort((a, b) => a.start.localeCompare(b.start))
}

export function firstDateOf(event: Event): EventDate | null {
  return datesOf(event)[0] ?? null
}

export function startOf(event: Event): string | null {
  return firstDateOf(event)?.start ?? null
}

// Letzter Tag über alle Termine (Festival-Ende oder letzter Tourstopp).
export function endDateOf(event: Event): string | null {
  const ends = event.dates.map((date) => date.end ?? date.start).sort()
  const last = ends.at(-1) ?? null
  return last && dayKey(last) !== dayKey(startOf(event)) ? last : null
}

export function locationOf(event: Event): Location | null {
  return firstDateOf(event)?.location ?? null
}

export function venueOf(event: Event): string | null {
  return locationOf(event)?.venue ?? null
}

export function lineupOf(event: Event, max = 3): string {
  const names = event.artists.map((artist) => artist.name)
  if (!names.length) return EMPTY
  const shown = names.slice(0, max).join(' · ')
  return names.length > max ? `${shown} +${names.length - max}` : shown
}

export function subtitleOf(event: Event): string {
  const others = event.artists.filter((artist) => artist.name !== event.name)
  if (others.length === event.artists.length) return lineupOf(event)
  if (others.length) return `mit ${others.map((artist) => artist.name).join(' · ')}`
  const members = event.artists[0]?.members ?? []
  return members.length ? members.map(memberName).join(', ') : EMPTY
}

export function genresOf(event: Event): string[] {
  return [...new Set(event.artists.flatMap((artist) => artist.genres))]
}

export function priceLabelOf(event: Event): string {
  const tickets = event.dates.find((date) => date.tickets.price != null)?.tickets
  return tickets ? formatPrice(tickets.price, tickets.currency) : EMPTY
}

export function presaleLabelOf(event: Event): string {
  const presale = event.dates.find((date) => date.tickets.presale != null)?.tickets.presale
  if (presale == null) return EMPTY
  return presale ? 'Vorverkauf' : 'Abendkasse'
}

export function ticketUrlOf(event: Event): string | null {
  return event.dates.find((date) => date.tickets.url)?.tickets.url ?? null
}

export function placeOf(location: Location | null | undefined): string {
  const parts = [location?.city, location?.region ?? location?.country].filter(Boolean)
  return parts.length ? parts.join(' · ') : EMPTY
}

export function streetOf(location: Location | null | undefined): string {
  const parts = [location?.street, location?.houseNumber].filter(Boolean)
  return parts.length ? parts.join(' ') : EMPTY
}

export function postalCityOf(location: Location | null | undefined): string {
  const parts = [location?.postalCode, location?.city].filter(Boolean)
  return parts.length ? parts.join(' ') : EMPTY
}

export function posterDate(event: Event): string {
  const start = toDate(startOf(event))
  if (!start) return EMPTY
  const end = toDate(endDateOf(event))
  const month = (date: Date) => date.toLocaleDateString('de-DE', { month: 'long' })

  if (!end) {
    return `${start.getDate()}. ${month(start)} ${start.getFullYear()}`
  }
  if (start.getMonth() === end.getMonth() && start.getFullYear() === end.getFullYear()) {
    return `${start.getDate()}.–${end.getDate()}. ${month(start)} ${start.getFullYear()}`
  }
  return `${start.getDate()}. ${month(start)} – ${end.getDate()}. ${month(end)} ${end.getFullYear()}`
}

export function fallback(value: string | number | null | undefined): string {
  return value == null || !String(value).trim() ? EMPTY : String(value)
}

// Das Backend liefert "2026-07-10T00:00:00" ohne Zeitzone; das ist lokale Zeit.
export function toDate(value: string | null | undefined): Date | null {
  if (!value) return null
  const date = new Date(value.includes('T') ? value : `${value}T00:00:00`)
  return Number.isNaN(date.getTime()) ? null : date
}

function dayKey(value: string | null | undefined): string | null {
  return value ? value.slice(0, 10) : null
}

export function longDate(value: string | null | undefined): string {
  const date = toDate(value)
  if (!date) return EMPTY
  return date.toLocaleDateString('de-DE', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function shortDate(value: string | null | undefined): string {
  const date = toDate(value)
  if (!date) return EMPTY
  return date.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })
}

export function weekday(value: string | null | undefined): string {
  const date = toDate(value)
  return date ? date.toLocaleDateString('de-DE', { weekday: 'long' }) : EMPTY
}

// Flyer nennen oft nur ein Datum; 00:00 bedeutet dann "keine Uhrzeit bekannt".
export function plainTime(value: string | null | undefined): string {
  const date = toDate(value)
  if (!date || (date.getHours() === 0 && date.getMinutes() === 0)) return EMPTY
  return date.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
}

export function dateWithTime(value: string | null | undefined): string {
  const parts = [longDate(value), plainTime(value)].filter((part) => part !== EMPTY)
  return parts.length ? parts.join(', ') : EMPTY
}

export function formatPrice(value: number | null | undefined, currency?: string | null): string {
  if (value == null) return EMPTY
  try {
    return value.toLocaleString('de-DE', { style: 'currency', currency: currency || 'EUR' })
  } catch {
    // Kein ISO-Währungscode (z. B. "€" aus dem Flyer)
    return `${value.toLocaleString('de-DE')} ${currency}`
  }
}

export function memberName(member: Member): string {
  const realName = [member.firstName, member.lastName].filter(Boolean).join(' ')
  return member.artistName || realName || EMPTY
}

export function isMultiDay(event: Event): boolean {
  return endDateOf(event) !== null
}

export function weekdayShort(value: string | null | undefined): string {
  const date = toDate(value)
  return date ? date.toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '') : EMPTY
}

export function dayOfMonth(value: string | null | undefined): string {
  const date = toDate(value)
  return date ? String(date.getDate()).padStart(2, '0') : EMPTY
}

export function monthShort(value: string | null | undefined): string {
  const date = toDate(value)
  return date ? date.toLocaleDateString('de-DE', { month: 'short' }).replace('.', '') : EMPTY
}

export function monthOf(value: string | null | undefined): { key: string; label: string } {
  const date = toDate(value)
  if (!date) return { key: 'ohne-datum', label: 'Ohne Datum' }
  return {
    key: `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`,
    label: date.toLocaleDateString('de-DE', { month: 'long', year: 'numeric' }),
  }
}

const DAY_MS = 86_400_000
const relativeFormat = new Intl.RelativeTimeFormat('de-DE', { numeric: 'auto' })

export function startOfToday(): Date {
  const now = new Date()
  return new Date(now.getFullYear(), now.getMonth(), now.getDate())
}

export function daysUntil(value: string | null | undefined, today: Date): number | null {
  const date = toDate(dayKey(value))
  return date ? Math.round((date.getTime() - today.getTime()) / DAY_MS) : null
}

export function isPast(event: Event, today: Date): boolean {
  const days = daysUntil(endDateOf(event) ?? startOf(event), today)
  return days !== null && days < 0
}

export function isRunning(event: Event, today: Date): boolean {
  const start = daysUntil(startOf(event), today)
  return start !== null && start < 0 && !isPast(event, today)
}

export function relativeLabel(event: Event, today: Date): string {
  if (event.status === 'CANCELLED' || event.status === 'SOLD_OUT') return STATUS_LABELS[event.status]
  if (isRunning(event, today)) return 'läuft gerade'
  const days = daysUntil(startOf(event), today)
  if (days === null) return EMPTY
  const size = Math.abs(days)
  if (size < 14) return relativeFormat.format(days, 'day')
  if (size < 60) return relativeFormat.format(Math.round(days / 7), 'week')
  return relativeFormat.format(Math.round(days / 30), 'month')
}

export function countdownOf(event: Event, today: Date): { value: string; unit: string } {
  if (isRunning(event, today)) return { value: 'Jetzt', unit: 'läuft gerade' }
  const days = daysUntil(startOf(event), today)
  if (days === null) return { value: EMPTY, unit: '' }
  if (days === 0) return { value: 'Heute', unit: 'geht’s los' }
  return { value: String(days), unit: days === 1 ? 'Tag bis Beginn' : 'Tage bis Beginn' }
}
