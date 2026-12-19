import { describe, expect, it } from "vitest"

import { isStale, meterColorClass, statusFor } from "@/lib/thresholds"
import { makeThresholds } from "@/test/fixtures"

describe("statusFor", () => {
  it.each([
    ["cpu", 74.9, "ok"],
    ["cpu", 75, "warning"],
    ["cpu", 89.9, "warning"],
    ["cpu", 90, "critical"],
    ["memory", 79.9, "ok"],
    ["memory", 80, "warning"],
    ["disk", 95, "critical"],
  ] as const)("%s at %s%% is %s", (metric, percent, expected) => {
    expect(statusFor(makeThresholds(), metric, percent)).toBe(expected)
  })

  it("uses whatever limits it is given (the backend's, not hard-coded ones)", () => {
    const thresholds = { ...makeThresholds(), cpu: { warning: 5, critical: 50 } }

    expect(statusFor(thresholds, "cpu", 4.9)).toBe("ok")
    expect(statusFor(thresholds, "cpu", 5)).toBe("warning")
    expect(statusFor(thresholds, "cpu", 50)).toBe("critical")
  })
})

describe("meterColorClass", () => {
  it("uses the series colour when healthy and status colours otherwise", () => {
    expect(meterColorClass("ok")).toBe("bg-chart-1")
    expect(meterColorClass("warning")).toBe("bg-status-warning")
    expect(meterColorClass("critical")).toBe("bg-status-critical")
  })
})

describe("isStale", () => {
  const now = Date.parse("2026-12-18T03:44:00Z")

  it("is fresh within 30 seconds and stale after", () => {
    expect(isStale("2026-12-18T03:43:30Z", now)).toBe(false)
    expect(isStale("2026-12-18T03:43:29Z", now)).toBe(true)
  })
})
