import { describe, expect, it } from "vitest"

import {
  isolatedRows,
  largestValue,
  missingReason,
  rowRange,
  rowValue,
  toChartData,
  type ChartRow,
} from "@/lib/series-chart-data"
import { SERIES_START, bucket, bucketedSeries, gapAt, isoAt, rawPoint, rawSeries, stats } from "@/test/series-fixtures"

const T0 = Date.parse(SERIES_START)
const at = (seconds: number) => T0 + seconds * 1000
const kinds = (rows: ChartRow[]) => rows.map((row) => row.kind)
const values = (rows: ChartRow[], metric = "cpu_usage_percent") => rows.map((row) => rowValue(row, metric))

// --- Raw ----------------------------------------------------------------------------

describe("raw series", () => {
  it("keeps one row per snapshot with its id, exact time and values", () => {
    const data = toChartData(rawSeries([rawPoint(1, 0, { cpu_usage_percent: 42.1 }), rawPoint(2, 6.412817, { cpu_usage_percent: 43 })]))

    expect(data.resolution).toBe("raw")
    expect(data.bucketSeconds).toBeNull()
    expect(data.rows).toEqual([
      { kind: "raw", time: at(0), snapshotId: 1, values: { cpu_usage_percent: 42.1 } },
      { kind: "raw", time: at(6.412), snapshotId: 2, values: { cpu_usage_percent: 43 } },
    ])
  })

  it("shows the whole requested window on the axis", () => {
    const data = toChartData(rawSeries([rawPoint(1, 300, { cpu_usage_percent: 1 })], { endSeconds: 900 }))
    expect(data.domain).toEqual([at(0), at(900)])
  })

  it("carries the window's totals, counting every gap even when only some are listed", () => {
    const response = rawSeries([rawPoint(1, 0, { cpu_usage_percent: 1 })], {
      gaps: [gapAt(6, 900)], gap_count: 2, total_gap_seconds: 900, gaps_truncated: true,
    })
    const data = toChartData(response)
    expect([data.samples, data.expectedSamples, data.gapCount, data.totalGapSeconds]).toEqual([1, 150, 2, 900])
  })

  it("keeps a missing value as null, never 0", () => {
    const data = toChartData(rawSeries([rawPoint(1, 0, { cpu_usage_percent: null }), rawPoint(2, 6, { cpu_usage_percent: 0 })]))
    expect(values(data.rows)).toEqual([null, 0])
  })

  it("breaks the line inside every listed gap and never invents a value there", () => {
    const response = rawSeries(
      [rawPoint(1, 30, { cpu_usage_percent: 5 }), rawPoint(2, 36, { cpu_usage_percent: 6 }), rawPoint(3, 60, { cpu_usage_percent: 7 })],
      { endSeconds: 120, gaps: [gapAt(0, 30), gapAt(36, 60), gapAt(60, 120)], gap_count: 3 },
    )
    const data = toChartData(response)

    expect(kinds(data.rows)).toEqual(["break", "raw", "raw", "break", "raw", "break"])
    expect(data.rows[3].time).toBe(at(48)) // midway through the 36–60 s gap
    expect(values(data.rows)).toEqual([null, 5, 6, null, 7, null])
    expect(data.gaps).toEqual([
      { start: at(0), end: at(30), seconds: 30 },
      { start: at(36), end: at(60), seconds: 24 },
      { start: at(60), end: at(120), seconds: 60 },
    ])
  })

  it("breaks a gap that starts at a snapshot exactly on the window start", () => {
    const response = rawSeries([rawPoint(1, 0, { cpu_usage_percent: 1 }), rawPoint(2, 30, { cpu_usage_percent: 2 })], {
      endSeconds: 36, gaps: [gapAt(0, 30)], gap_count: 1,
    })
    expect(kinds(toChartData(response).rows)).toEqual(["raw", "break", "raw"])
  })

  it("does not break lines between snapshots that are not in a gap", () => {
    const response = rawSeries([0, 6, 12, 18].map((s, i) => rawPoint(i + 1, s, { cpu_usage_percent: i })), { endSeconds: 24 })
    expect(kinds(toChartData(response).rows)).toEqual(["raw", "raw", "raw", "raw"])
  })

  it("keeps snapshots with equal timestamps in the API's order", () => {
    const response = rawSeries([rawPoint(7, 6, { cpu_usage_percent: 1 }), rawPoint(5, 6, { cpu_usage_percent: 2 })], { endSeconds: 12 })
    expect(toChartData(response).rows.map((row) => row.kind === "raw" && row.snapshotId)).toEqual([7, 5])
  })

  it("with truncated gaps, also breaks between snapshots further apart than the fallback limit", () => {
    // Only the largest gap (100–200 s) was listed; the 30–60 s gap was not.
    const points = [0, 30, 60, 100, 200].map((s, i) => rawPoint(i + 1, s, { cpu_usage_percent: i }))
    const response = rawSeries(points, { endSeconds: 206, gaps: [gapAt(100, 200)], gap_count: 3, gaps_truncated: true })

    const data = toChartData(response, { fallbackGapSeconds: 18 })

    // Breaks: 0–30, 30–60, 60–100 (fallback) and 100–200 (listed, and the fallback again).
    expect(values(data.rows).filter((value) => value !== null)).toEqual([0, 1, 2, 3, 4])
    expect(isolatedRows(data.rows, "cpu_usage_percent").size).toBe(5)
    expect(data.gapsTruncated).toBe(true)
    expect(data.gapCount).toBe(3)
  })

  it("does not apply the fallback when the gaps were not truncated", () => {
    const points = [0, 30].map((s, i) => rawPoint(i + 1, s, { cpu_usage_percent: i }))
    const data = toChartData(rawSeries(points, { endSeconds: 36 }), { fallbackGapSeconds: 18 })
    expect(kinds(data.rows)).toEqual(["raw", "raw"])
  })
})

// --- Bucketed -----------------------------------------------------------------------

describe("bucketed series", () => {
  it("places each bucket at its midpoint with its counts and expected samples", () => {
    const response = bucketedSeries([bucket(0, 30, 4, { cpu_usage_percent: stats(12.5, 1, 90, 4) })], 30)
    const [row] = toChartData(response).rows

    expect(row).toEqual({
      kind: "bucket",
      time: at(15),
      start: at(0),
      end: at(30),
      samples: 4,
      expectedSamples: 5,
      values: { cpu_usage_percent: { avg: 12.5, min: 1, max: 90, count: 4 } },
    })
    expect(rowValue(row, "cpu_usage_percent")).toBe(12.5)
    expect(rowRange(row, "cpu_usage_percent")).toEqual([1, 90])
  })

  it("counts expected samples of a shorter last bucket from its own length", () => {
    const response = bucketedSeries(
      [bucket(0, 30, 5, { cpu_usage_percent: stats(1, 1, 1, 5) }), { start: isoAt(30), end: isoAt(42), samples: 2, values: { cpu_usage_percent: stats(1, 1, 1, 2) } }],
      30,
      { endSeconds: 42 },
    )
    const rows = toChartData(response).rows
    expect(rows.map((row) => row.kind === "bucket" && row.expectedSamples)).toEqual([5, 2])
    expect(rows[1].time).toBe(at(36))
  })

  it("keeps empty buckets as null, so the line breaks there", () => {
    const response = bucketedSeries(
      [
        bucket(0, 30, 5, { cpu_usage_percent: stats(10, 5, 15, 5) }),
        bucket(30, 30, 0, { cpu_usage_percent: stats(null, null, null, 0) }),
        bucket(60, 30, 5, { cpu_usage_percent: stats(20, 15, 25, 5) }),
      ],
      30,
    )
    const rows = toChartData(response).rows
    expect(values(rows)).toEqual([10, null, 20])
    expect(rowRange(rows[1], "cpu_usage_percent")).toBeNull()
  })

  it("breaks for a gap at least one bucket long even when no bucket is empty", () => {
    // 60 s buckets; the agent was silent 10–100 s, so both buckets have one snapshot each.
    const response = bucketedSeries(
      [bucket(0, 60, 1, { cpu_usage_percent: stats(5, 5, 5, 1) }), bucket(60, 60, 1, { cpu_usage_percent: stats(6, 6, 6, 1) })],
      60,
      { gaps: [gapAt(0, 10), gapAt(10, 100), gapAt(100, 120)], gap_count: 3 },
    )
    const rows = toChartData(response).rows

    expect(kinds(rows)).toEqual(["bucket", "break", "bucket"])
    expect(rows[1].time).toBe(at(55))
    expect(isolatedRows(rows, "cpu_usage_percent")).toEqual(new Set([0, 2]))
  })

  it("breaks for a gap exactly one bucket long, but not one a microsecond shorter", () => {
    const series = (gapEnd: number) =>
      bucketedSeries(
        [bucket(0, 60, 2, { cpu_usage_percent: stats(5, 5, 5, 2) }), bucket(60, 60, 2, { cpu_usage_percent: stats(6, 6, 6, 2) })],
        60,
        { gaps: [gapAt(30, gapEnd)], gap_count: 1 },
      )
    expect(kinds(toChartData(series(90)).rows)).toEqual(["bucket", "break", "bucket"])
    expect(kinds(toChartData(series(89.999999)).rows)).toEqual(["bucket", "bucket"])
  })

  it("does not cut the line for gaps shorter than a bucket", () => {
    const response = bucketedSeries(
      [bucket(0, 60, 7, { cpu_usage_percent: stats(5, 5, 5, 7) }), bucket(60, 60, 8, { cpu_usage_percent: stats(6, 6, 6, 8) })],
      60,
      { gaps: [gapAt(50, 75)], gap_count: 1 },
    )
    const data = toChartData(response)
    expect(kinds(data.rows)).toEqual(["bucket", "bucket"])
    expect(data.gaps).toHaveLength(1) // still listed, so the chart can shade it
  })
})

// --- Missing values and isolated points ------------------------------------------------

describe("missingReason", () => {
  it("tells no snapshots apart from snapshots without the metric", () => {
    const response = bucketedSeries(
      [
        bucket(0, 30, 0, { load_1: stats(null, null, null, 0) }),
        bucket(30, 30, 5, { load_1: stats(null, null, null, 0) }),
        bucket(60, 30, 5, { load_1: stats(1, 1, 1, 5) }),
      ],
      30,
    )
    const rows = toChartData(response).rows
    expect(rows.map((row) => missingReason(row, "load_1"))).toEqual(["no-snapshots", "not-recorded", null])
  })

  it("reads a raw null as not recorded and a break as no snapshots", () => {
    const response = rawSeries([rawPoint(1, 0, { load_1: null }), rawPoint(2, 60, { load_1: 1 })], {
      endSeconds: 66, gaps: [gapAt(0, 60)], gap_count: 1,
    })
    const rows = toChartData(response).rows
    expect(rows.map((row) => missingReason(row, "load_1"))).toEqual(["not-recorded", "no-snapshots", null])
  })

  it("reads a metric the response doesn't contain as not recorded", () => {
    const rows = toChartData(rawSeries([rawPoint(1, 0, { cpu_usage_percent: 1 })])).rows
    expect(rowValue(rows[0], "load_1")).toBeNull()
    expect(missingReason(rows[0], "load_1")).toBe("not-recorded")
  })
})

describe("isolatedRows", () => {
  it("flags values with no neighbouring value, including at the edges", () => {
    const response = rawSeries(
      [null, 2, null, 4, 5, null, 7].map((value, i) => rawPoint(i + 1, i * 6, { cpu_usage_percent: value })),
      { endSeconds: 42 },
    )
    expect(isolatedRows(toChartData(response).rows, "cpu_usage_percent")).toEqual(new Set([1, 6]))
  })

  it("flags a single snapshot", () => {
    const rows = toChartData(rawSeries([rawPoint(1, 0, { cpu_usage_percent: 3 })])).rows
    expect(isolatedRows(rows, "cpu_usage_percent")).toEqual(new Set([0]))
  })
})

describe("largestValue", () => {
  it("uses bucket maxima, not just averages, and ignores nulls", () => {
    const response = bucketedSeries(
      [bucket(0, 30, 5, { a: stats(10, 1, 95, 5), b: stats(null, null, null, 0) }), bucket(30, 30, 0, { a: stats(null, null, null, 0), b: stats(null, null, null, 0) })],
      30,
    )
    expect(largestValue(toChartData(response).rows, ["a", "b"])).toBe(95)
  })

  it("is 0 when nothing has a value", () => {
    expect(largestValue(toChartData(rawSeries([rawPoint(1, 0, { cpu_usage_percent: null })])).rows, ["cpu_usage_percent"])).toBe(0)
  })
})
