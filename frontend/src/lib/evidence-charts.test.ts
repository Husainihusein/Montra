import { describe, expect, it } from "vitest"

import type { EvidenceRef, EvidenceSummary, Finding } from "@/api/types"
import {
  INVESTIGATION_MAX_POINTS,
  MAX_LINES_PER_CHART,
  availableRanges,
  chartGroups,
  fallbackGapSeconds,
  rangeSearch,
  zoomTarget,
  chartableMetrics,
  groupByUnit,
  locateSnapshot,
  parseChartRange,
  rangeWindow,
  sampleDifference,
  seriesRequest,
  snapshotTargets,
} from "@/lib/evidence-charts"
import { makeInvestigation } from "@/test/fixtures"
import { REAL_INVESTIGATION } from "@/test/investigation-fixture"
import { bucket, bucketedSeries, metricInfo, rawPoint, rawSeries, stats } from "@/test/series-fixtures"

function ref(overrides: Partial<EvidenceRef>): EvidenceRef {
  return {
    kind: "series", metric: null, snapshot_id: null, timestamp: null, start: null, end: null,
    name: null, path: null, value: null, note: null, ...overrides,
  }
}

const withRefs = (evidence_refs: EvidenceRef[]): Pick<Finding, "evidence_refs"> => ({ evidence_refs })
const realFinding = (ruleId: string) => REAL_INVESTIGATION.findings.find((finding) => finding.rule_id === ruleId)!

const PEAK = ref({ kind: "snapshot", metric: "memory_usage_percent", snapshot_id: 446, timestamp: "2026-12-19T06:28:16Z", value: 57.2, note: "highest value in the window" })
const WINDOW = { window_start: "2026-12-19T07:52:02.071201Z", window_end: "2026-12-19T08:07:02.071201Z" }
const LOAD_TIME = Date.parse("2026-12-20T12:00:00Z")

// --- Which metrics a finding charts ----------------------------------------------

describe("chartableMetrics", () => {
  it("takes series and snapshot metrics in order, without repeats", () => {
    const finding = withRefs([
      ref({ metric: "memory_usage_percent" }),
      ref({ kind: "snapshot", metric: "memory_usage_percent", snapshot_id: 1 }),
      ref({ metric: "swap_in_mb_s" }),
    ])
    expect(chartableMetrics(finding)).toEqual(["memory_usage_percent", "swap_in_mb_s"])
  })

  it("includes a snapshot's metric even without a series reference for it", () => {
    // Real disk.io_activity: series on disk_write_iops, peak on the derived disk_iops.
    expect(chartableMetrics(realFinding("disk.io_activity"))).toEqual(["disk_write_iops", "disk_iops"])
    // Real cpu.load (trimmed fixture): peak on load_1, series on cpu_usage_percent.
    expect(chartableMetrics(realFinding("cpu.load"))).toEqual(["load_1", "cpu_usage_percent"])
  })

  it("leaves out per-interface counters, unknown metrics and other reference kinds", () => {
    const finding = withRefs([
      ref({ kind: "snapshot", metric: "network_interfaces", snapshot_id: 9 }),
      ref({ metric: "load_1_per_core" }),
      ref({ kind: "window", start: WINDOW.window_start, end: WINDOW.window_end }),
      ref({ kind: "device", name: "sdd" }),
      ref({ metric: null }),
    ])
    expect(chartableMetrics(finding)).toEqual([])
    expect(chartableMetrics(realFinding("network.errors_drops"))).toEqual([])
  })

  it("never asks for more than 8 metrics", () => {
    const names = ["cpu_usage_percent", "cpu_user_percent", "cpu_system_percent", "cpu_iowait_percent", "cpu_steal_percent",
      "load_1", "load_5", "load_15", "logical_cores"] as const
    expect(chartableMetrics(withRefs(names.map((metric) => ref({ metric }))))).toHaveLength(8)
  })
})

describe("snapshotTargets", () => {
  it("lists cited snapshots on chartable metrics with what the investigation recorded", () => {
    expect(snapshotTargets(withRefs([PEAK, ref({ metric: "swap_in_mb_s" })]))).toEqual([
      { snapshotId: 446, metric: "memory_usage_percent", timestamp: "2026-12-19T06:28:16Z", recordedValue: 57.2, note: "highest value in the window" },
    ])
  })

  it("skips snapshots without an id or on metrics that can't be charted", () => {
    const finding = withRefs([
      ref({ kind: "snapshot", metric: "load_1", snapshot_id: null }),
      ref({ kind: "snapshot", metric: "network_interfaces", snapshot_id: 3 }),
    ])
    expect(snapshotTargets(finding)).toEqual([])
  })
})

// --- Ranges and windows -------------------------------------------------------------

describe("ranges", () => {
  it("offers the snapshot range only when a cited snapshot has a time", () => {
    expect(availableRanges(withRefs([PEAK]))).toEqual(["window", "context", "snapshot"])
    expect(availableRanges(withRefs([{ ...PEAK, timestamp: null }]))).toEqual(["window", "context"])
    expect(availableRanges(withRefs([{ ...PEAK, timestamp: "not a time" }]))).toEqual(["window", "context"])
  })

  it.each([
    [null, "window"],
    ["context", "context"],
    ["snapshot", "snapshot"],
    ["everything", "window"],
  ] as const)("reads ?range=%s as %s", (value, expected) => {
    expect(parseChartRange(value, withRefs([PEAK]))).toBe(expected)
  })

  it("falls back to the window when the snapshot range isn't available", () => {
    expect(parseChartRange("snapshot", withRefs([ref({ metric: "load_1" })]))).toBe("window")
  })
})

describe("rangeWindow", () => {
  it("passes the investigation window through exactly, microseconds included", () => {
    expect(rangeWindow("window", WINDOW, withRefs([]), LOAD_TIME)).toEqual({
      start: "2026-12-19T07:52:02.071201Z",
      end: "2026-12-19T08:07:02.071201Z",
    })
  })

  it("adds one window length on each side for context", () => {
    expect(rangeWindow("context", WINDOW, withRefs([]), LOAD_TIME)).toEqual({
      start: "2026-12-19T07:37:02.071Z",
      end: "2026-12-19T08:22:02.071Z",
    })
  })

  it("never extends context past load time, but always keeps the investigation window inside", () => {
    const loadedSoonAfter = Date.parse("2026-12-19T08:10:00Z")
    expect(rangeWindow("context", WINDOW, withRefs([]), loadedSoonAfter)?.end).toBe("2026-12-19T08:10:00.000Z")
    // A client clock behind the stored end still covers the whole investigation window.
    const clockBehind = Date.parse("2026-12-19T08:00:00Z")
    expect(rangeWindow("context", WINDOW, withRefs([]), clockBehind)?.end).toBe("2026-12-19T08:07:02.071Z")
  })

  it("centres the snapshot range on the cited snapshot, ±5 minutes", () => {
    expect(rangeWindow("snapshot", WINDOW, withRefs([PEAK]), LOAD_TIME)).toEqual({
      start: "2026-12-19T06:23:16.000Z",
      end: "2026-12-19T06:33:16.000Z",
    })
  })

  it("keeps the snapshot inside its range when it is very recent", () => {
    const snapshotTime = Date.parse("2026-12-19T06:28:16Z")
    const window = rangeWindow("snapshot", WINDOW, withRefs([PEAK]), snapshotTime + 60_000)!
    expect(window.end).toBe("2026-12-19T06:29:16.000Z")
    expect(Date.parse(window.end)).toBeGreaterThan(snapshotTime)
  })

  it("has no snapshot range without a cited snapshot", () => {
    expect(rangeWindow("snapshot", WINDOW, withRefs([]), LOAD_TIME)).toBeUndefined()
  })
})

describe("rangeSearch", () => {
  it("sets the range and keeps the page's other parameters", () => {
    const current = new URLSearchParams("category=disk&finding=disk.io_activity")
    expect(rangeSearch(current, "snapshot")).toBe("?category=disk&finding=disk.io_activity&range=snapshot")
    expect(rangeSearch(new URLSearchParams("finding=a&range=snapshot"), "context")).toBe("?finding=a&range=context")
  })

  it("leaves the default range out of the URL", () => {
    expect(rangeSearch(new URLSearchParams("finding=a&range=context"), "window")).toBe("?finding=a")
    expect(rangeSearch(new URLSearchParams(), "window")).toBe("?")
  })
})

describe("zoomTarget", () => {
  it("is the first cited snapshot with a usable time", () => {
    const later = { ...PEAK, snapshot_id: 447 }
    expect(zoomTarget(withRefs([{ ...PEAK, timestamp: null }, later]))?.snapshotId).toBe(447)
    expect(zoomTarget(withRefs([ref({ metric: "load_1" })]))).toBeUndefined()
  })
})

describe("fallbackGapSeconds", () => {
  it("uses the investigation's own gap factor times the expected interval", () => {
    const investigation = makeInvestigation() // limits.gap_factor = 3
    expect(fallbackGapSeconds(investigation, { expected_interval_seconds: 6 })).toBe(18)
    const stricter = makeInvestigation({ evidence_summary: { limits: { gap_factor: 2 } } })
    expect(fallbackGapSeconds(stricter, { expected_interval_seconds: 10 })).toBe(20)
  })

  it("falls back to the engine default of 3 when no usable factor was stored", () => {
    const summaries: EvidenceSummary[] = [{}, { limits: {} }, { limits: { gap_factor: 0 } }]
    for (const evidence_summary of summaries) {
      expect(fallbackGapSeconds(makeInvestigation({ evidence_summary }), { expected_interval_seconds: 6 })).toBe(18)
    }
  })
})

describe("seriesRequest", () => {
  it("asks for the finding's metrics over the range with the investigation max_points", () => {
    const investigation = makeInvestigation()
    expect(seriesRequest(realFinding("disk.io_activity"), investigation, "window", LOAD_TIME)).toEqual({
      hostname: "montra-dev",
      metrics: ["disk_write_iops", "disk_iops"],
      start: investigation.window_start,
      end: investigation.window_end,
      maxPoints: INVESTIGATION_MAX_POINTS,
    })
    expect(INVESTIGATION_MAX_POINTS).toBe(1000)
  })

  it("asks for nothing when there is nothing to chart", () => {
    expect(seriesRequest(realFinding("network.errors_drops"), makeInvestigation(), "window", LOAD_TIME)).toBeUndefined()
    expect(seriesRequest(withRefs([ref({ metric: "load_1" })]), makeInvestigation(), "snapshot", LOAD_TIME)).toBeUndefined()
  })
})

// --- Locating a cited snapshot --------------------------------------------------------

describe("locateSnapshot (snapshot_id only)", () => {
  const target = snapshotTargets(withRefs([PEAK]))[0]

  it("finds the snapshot by id and reads its stored value", () => {
    const response = rawSeries([
      rawPoint(445, 0, { memory_usage_percent: 50 }),
      rawPoint(446, 6, { memory_usage_percent: 57.248 }),
    ])
    const location = locateSnapshot(response, target)
    expect(location).toMatchObject({ status: "found", value: 57.248 })
    expect(location.status === "found" && location.point.snapshot_id).toBe(446)
  })

  it("never matches by timestamp: another snapshot at the cited time is not the cited snapshot", () => {
    const sameTime = rawSeries([{ timestamp: "2026-12-19T06:28:16Z", snapshot_id: 999, values: { memory_usage_percent: 57.2 } }])
    expect(locateSnapshot(sameTime, target)).toEqual({ status: "missing" })
  })

  it("reports a found snapshot without a value as null, not 0", () => {
    const response = rawSeries([rawPoint(446, 0, { memory_usage_percent: null })])
    expect(locateSnapshot(response, target)).toMatchObject({ status: "found", value: null })
  })

  it("can't pinpoint a snapshot in buckets", () => {
    const response = bucketedSeries([bucket(0, 30, 5, { memory_usage_percent: stats(57, 50, 60, 5) })], 30)
    expect(locateSnapshot(response, target)).toEqual({ status: "bucketed" })
  })
})

// --- Grouping and sample differences --------------------------------------------------

describe("groupByUnit", () => {
  it("draws metrics sharing a unit together, in the order they first appear", () => {
    const groups = groupByUnit([
      metricInfo("memory_usage_percent", { unit: "%" }),
      metricInfo("swap_in_mb_s", { unit: "MB/s" }),
      metricInfo("swap_usage_percent", { unit: "%" }),
      metricInfo("load_1", { unit: null }),
    ])
    expect(groups.map((group) => [group.unit, group.metrics.map((metric) => metric.name)])).toEqual([
      ["%", ["memory_usage_percent", "swap_usage_percent"]],
      ["MB/s", ["swap_in_mb_s"]],
      [null, ["load_1"]],
    ])
  })
})

describe("chartGroups", () => {
  it("draws one chart per unit when no unit has more lines than colours", () => {
    const groups = chartGroups([
      metricInfo("disk_read_iops", { unit: "IOPS" }),
      metricInfo("disk_write_iops", { unit: "IOPS" }),
      metricInfo("disk_iops", { unit: "IOPS" }),
      metricInfo("cpu_iowait_percent", { unit: "%" }),
    ])
    expect(groups.map((group) => group.metrics.length)).toEqual([3, 1])
  })

  it("splits a unit with more lines than series colours into further charts of that unit", () => {
    const names = ["cpu_usage_percent", "cpu_user_percent", "cpu_system_percent", "cpu_iowait_percent"] as const
    const groups = chartGroups(names.map((name) => metricInfo(name)))
    expect(MAX_LINES_PER_CHART).toBe(3)
    expect(groups.map((group) => [group.unit, group.metrics.map((metric) => metric.name)])).toEqual([
      ["%", ["cpu_usage_percent", "cpu_user_percent", "cpu_system_percent"]],
      ["%", ["cpu_iowait_percent"]],
    ])
  })
})

describe("sampleDifference", () => {
  const investigation = makeInvestigation() // evidence_summary.samples = 148

  it("reports both counts when snapshots arrived after the investigation ran", () => {
    expect(sampleDifference({ samples: 152 }, investigation, "window")).toEqual({ now: 152, used: 148 })
  })

  it("says nothing when the counts match, for other ranges, or when no count was recorded", () => {
    expect(sampleDifference({ samples: 148 }, investigation, "window")).toBeUndefined()
    expect(sampleDifference({ samples: 300 }, investigation, "context")).toBeUndefined()
    const unrecorded = makeInvestigation({ evidence_summary: {} })
    expect(sampleDifference({ samples: 3 }, unrecorded, "window")).toBeUndefined()
  })
})
