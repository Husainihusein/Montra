/**
 * Investigation windows: the form works in the browser's local time; the API takes and returns
 * UTC timestamps with a timezone.
 */

/** A <input type="datetime-local"> value ("2026-12-19T14:30") as the local instant it names. */
export function parseLocalDateTime(value: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/.test(value)) return null
  const date = new Date(value) // no offset in the string: parsed as local time
  return Number.isNaN(date.getTime()) ? null : date
}

/** A local instant as a datetime-local value, to the minute (for defaults and max=). */
export function toLocalDateTimeValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0")
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** The browser's time zone name, e.g. "Asia/Kuala_Lumpur", shown so local times are unambiguous. */
export function localTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone
}

/** "15 min", "1 h", "6 h", "1 h 30 min", "24 h" for a window length in minutes. */
export function formatWindowLength(minutes: number): string {
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return rest ? `${hours} h ${rest} min` : `${hours} h`
}

/**
 * A window in local time: "19 Dec 2026, 14:00–14:15", or both dates in full when it crosses
 * midnight: "18 Dec 2026, 23:30 – 19 Dec 2026, 00:30".
 */
export function formatWindow(startIso: string, endIso: string): string {
  const start = new Date(startIso)
  const end = new Date(endIso)
  const date = (d: Date) => d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" })
  const time = (d: Date) => d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })
  return date(start) === date(end)
    ? `${date(start)}, ${time(start)}–${time(end)}`
    : `${date(start)}, ${time(start)} – ${date(end)}, ${time(end)}`
}
