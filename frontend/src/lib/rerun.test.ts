import { describe, expect, it } from "vitest"

import { rerunRequest, windowMinutes } from "@/lib/rerun"
import { makeInvestigation } from "@/test/fixtures"

const stored = makeInvestigation({
  hostname: "db-1",
  scope: "disk",
  window_start: "2026-12-19T07:56:15.623393Z",
  window_end: "2026-12-19T08:56:15.623393Z",
})

describe("re-run requests", () => {
  it("repeats the same window: host, scope, length and the exact stored end time", () => {
    expect(rerunRequest(stored, true)).toEqual({
      hostname: "db-1",
      scope: "disk",
      window_minutes: 60,
      window_end: "2026-12-19T08:56:15.623393Z",
    })
  })

  it("repeats host, scope and length ending now (no end time sent)", () => {
    expect(rerunRequest(stored, false)).toEqual({ hostname: "db-1", scope: "disk", window_minutes: 60 })
  })

  it("derives the requested length from the stored window", () => {
    expect(windowMinutes({ window_start: "2026-12-18T08:00:00Z", window_end: "2026-12-19T08:00:00Z" })).toBe(1440)
  })
})
