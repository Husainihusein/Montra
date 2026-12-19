import { describe, expect, it } from "vitest"

import { formatWindow, formatWindowLength, parseLocalDateTime, toLocalDateTimeValue } from "@/lib/time-window"

describe("time window helpers", () => {
  it("parses a datetime-local value as local time and round-trips it", () => {
    const date = parseLocalDateTime("2026-12-19T14:30")!

    expect([date.getFullYear(), date.getMonth(), date.getDate(), date.getHours(), date.getMinutes()]).toEqual([2026, 11, 19, 14, 30])
    expect(toLocalDateTimeValue(date)).toBe("2026-12-19T14:30")
    // Sent to the API with a timezone.
    expect(date.toISOString()).toMatch(/Z$/)
  })

  it.each(["", "2026-12-19", "14:30", "2026-12-19 14:30", "2026-13-40T99:99", "nonsense"])("rejects %j", (value) => {
    expect(parseLocalDateTime(value)).toBeNull()
  })

  it.each([[15, "15 min"], [60, "1 h"], [90, "1 h 30 min"], [360, "6 h"], [1440, "24 h"]])("formats %i minutes as %s", (minutes, text) => {
    expect(formatWindowLength(minutes)).toBe(text)
  })

  it("shows one date for a window within a day and both dates across midnight", () => {
    const sameDay = formatWindow(new Date(2026, 11, 19, 14, 0).toISOString(), new Date(2026, 11, 19, 14, 15).toISOString())
    const overnight = formatWindow(new Date(2026, 11, 18, 23, 30).toISOString(), new Date(2026, 11, 19, 0, 30).toISOString())

    expect(sameDay).toMatch(/19.*14:00–14:15$/)
    expect(overnight).toMatch(/18.*23:30 – .*19.*00:30$/)
  })
})
