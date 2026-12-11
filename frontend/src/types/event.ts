// Spiegelt die Antwort von GET /api/events (Backend/Models/Responses/EventResponse.cs).
// Gegenüber dem KI-JSON des OllamaFlyerAnalyser heißen die Termine `dates` statt `events`,
// Tickets stehen pro Termin und Künstler haben `genres` als Liste.

export const EVENT_TYPES = ['CONCERT', 'PARTY', 'FESTIVAL', 'TOUR', 'OTHER'] as const

export type EventType = (typeof EVENT_TYPES)[number]

export type EventStatus = 'PLANNED' | 'SOLD_OUT' | 'CANCELLED' | 'FINISHED'

export interface Location {
  venue: string | null
  street: string | null
  houseNumber: string | null
  postalCode: string | null
  city: string | null
  district: string | null
  region: string | null
  state: string | null
  country: string | null
}

export interface Tickets {
  price: number | null
  currency: string | null
  presale: boolean | null
  url: string | null
}

export interface EventDate {
  start: string
  end: string | null
  doorsOpen: string | null
  location: Location
  tickets: Tickets
}

export interface Member {
  artistName: string
  firstName: string | null
  lastName: string | null
}

export interface Artist {
  name: string
  genres: string[]
  members: Member[]
  songs: string[]
  performance: string | null
}

export interface Organizer {
  name: string | null
  website: string | null
}

export interface Socials {
  instagram: string | null
  facebook: string | null
  tiktok: string | null
}

export interface Event {
  id: string
  name: string
  type: EventType
  status: EventStatus
  dates: EventDate[]
  artists: Artist[]
  organizer: Organizer
  ageRestriction: number | null
  description: string | null
  website: string | null
  socials: Socials
  extraInfo: string[]
}
