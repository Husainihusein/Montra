import { describe, expect, it } from "vitest"

import {
  MISSING,
  formatBytes,
  formatGb,
  formatPercent,
  formatRelativeTime,
  formatThroughput,
  throughputAxis,
} from "@/lib/format"

describe("formatThroughput (same rule as the agent)", () => {
  it.each([
    [0.0008, "0.80 KB/s"],
    [0.025, "25.00 KB/s"],
    [0.999, "999.00 KB/s"],
    [1, "1.00 MB/s"],
    [1.5, "1.50 MB/s"],
    [12.3456, "12.35 MB/s"],
  ])("%s MB/s → %s", (input, expected) => {
    expect(formatThroughput(input)).toBe(expected)
  })

  it("shows missing throughput (agent's first snapshot) as a dash", () => {
    expect(formatThroughput(null)).toBe(MISSING)
  })
})

describe("formatPercent", () => {
  it("uses one decimal", () => {
    expect(formatPercent(7.5)).toBe("7.5%")
    expect(formatPercent(100)).toBe("100.0%")
  })
})

describe("formatGb", () => {
  it("keeps one decimal below 100 GB and none above", () => {
    expect(formatGb(3.21)).toBe("3.2 GB")
    expect(formatGb(1006.85)).toBe("1007 GB")
  })
})

describe("formatBytes (decimal units)", () => {
  it.each([
    [512, "512 B"],
    [48213004, "48.2 MB"],
    [913552210, "913.6 MB"],
    [2_500_000_000, "2.5 GB"],
  ])("%s → %s", (input, expected) => {
    expect(formatBytes(input)).toBe(expected)
  })
})

describe("formatRelativeTime", () => {
  const now = Date.parse("2026-12-18T03:44:00Z")

  it.each([
    ["2026-12-18T03:44:00Z", "just now"],
    ["2026-12-18T03:43:42Z", "18s ago"],
    ["2026-12-18T03:40:00Z", "4m ago"],
    ["2026-12-18T00:44:00Z", "3h ago"],
    ["2026-12-16T03:44:00Z", "2d ago"],
  ])("%s → %s", (timestamp, expected) => {
    expect(formatRelativeTime(timestamp, now)).toBe(expected)
  })

  it("never shows a negative age when the agent clock is slightly ahead", () => {
    expect(formatRelativeTime("2026-12-18T03:44:05Z", now)).toBe("just now")
  })
})

describe("throughputAxis", () => {
  it("reads in KB/s when every visible value is under 1 MB/s", () => {
    const axis = throughputAxis(0.09)

    expect(axis.unit).toBe("KB/s")
    expect(axis.formatTick(0.025)).toBe("25")
    expect(axis.formatTick(0.0025)).toBe("2.5")
    expect(axis.formatTick(0)).toBe("0")
  })

  it("reads in MB/s from 1 MB/s upwards, like formatThroughput", () => {
    const axis = throughputAxis(2.8)

    expect(axis.unit).toBe("MB/s")
    expect(axis.formatTick(0.7)).toBe("0.7")
    expect(axis.formatTick(2.8)).toBe("2.8")
    expect(axis.formatTick(12)).toBe("12")
  })

  it("uses the same 1 MB/s boundary as the tooltip and tiles", () => {
    expect(throughputAxis(0.999).unit).toBe("KB/s")
    expect(throughputAxis(1).unit).toBe("MB/s")
  })
})
