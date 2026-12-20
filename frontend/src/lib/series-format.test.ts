import { describe, expect, it } from "vitest"

import { NOT_RECORDED, formatDuration, formatSeriesValue, seriesAxis, timeTickFormatter } from "@/lib/series-format"

describe("formatSeriesValue", () => {
  it.each([
    [42.13, "%", "42.1%"],
    [3.21, "GB", "3.2 GB"],
    [0.025, "MB/s", "25.00 KB/s"],
    [12.3456, "MB/s", "12.35 MB/s"],
    [9.975, "IOPS", `${(9.98).toLocaleString()} IOPS`], // two decimals below 100, as the evidence rounds
    [1234.56, "IOPS", `${(1234.6).toLocaleString()} IOPS`],
    [2.2, null, (2.2).toLocaleString()],
    [1_250_000, "inodes", `${(1_250_000).toLocaleString()} inodes`],
    [8, "cpus", "8 cpus"],
  ] as const)("%s %s → %s", (value, unit, expected) => {
    expect(formatSeriesValue(value, unit)).toBe(expected)
  })

  it("shows a missing value as not recorded, never 0", () => {
    for (const unit of ["%", "GB", "MB/s", "IOPS", null]) {
      expect(formatSeriesValue(null, unit)).toBe(NOT_RECORDED)
    }
  })

  it("shows a real zero as zero", () => {
    expect(formatSeriesValue(0, "%")).toBe("0.0%")
    expect(formatSeriesValue(0, "IOPS")).toBe("0 IOPS")
  })
})

describe("seriesAxis", () => {
  it("fixes percentages to 0–100", () => {
    const axis = seriesAxis("%", 12)
    expect(axis.domain).toEqual([0, 100])
    expect(axis.formatTick(50)).toBe("50%")
  })

  it("reads throughput in KB/s below 1 MB/s and MB/s above, like the dashboard", () => {
    expect(seriesAxis("MB/s", 0.5).unit).toBe("KB/s")
    expect(seriesAxis("MB/s", 0.5).formatTick(0.012)).toBe("12")
    expect(seriesAxis("MB/s", 4).unit).toBe("MB/s")
  })

  it("starts other units at 0 and abbreviates large counts", () => {
    const axis = seriesAxis("inodes", 2_000_000)
    expect(axis.domain).toEqual([0, "auto"])
    expect(axis.unit).toBe("inodes")
    expect(axis.formatTick(1_500_000)).toBe(`${(1.5).toLocaleString()}M`)
    expect(axis.formatTick(25_000)).toBe("25k")
    expect(axis.formatTick(950)).toBe("950")
    expect(axis.formatTick(2.5)).toBe((2.5).toLocaleString())
  })
})

describe("timeTickFormatter", () => {
  const time = Date.UTC(2026, 11, 19, 10, 4, 7)
  const local = new Date(time)

  it("shows seconds for spans up to an hour", () => {
    expect(timeTickFormatter(15 * 60_000)(time)).toBe(
      local.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }),
    )
  })

  it("shows minutes for spans up to a day", () => {
    expect(timeTickFormatter(6 * 3_600_000)(time)).toBe(
      local.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }),
    )
  })

  it("adds the date beyond a day", () => {
    const label = timeTickFormatter(72 * 3_600_000)(time)
    expect(label).toBe(local.toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }))
    expect(label).toContain(String(local.getDate()))
  })
})

describe("formatDuration", () => {
  it.each([
    [0, "0 s"],
    [45, "45 s"],
    [24.4, "24 s"],
    [60, "1 min"],
    [200, "3 min 20 s"],
    [3600, "1 h"],
    [7500, "2 h 5 min"],
    [86_400, "1 d"],
    [3 * 86_400 + 4 * 3600 + 59, "3 d 4 h"],
  ])("%s s reads as %s", (seconds, expected) => {
    expect(formatDuration(seconds)).toBe(expected)
  })
})
