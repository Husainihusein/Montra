import { describe, expect, it } from "vitest"

import { spreadLabels, toChartPoints, typicalIntervalMs } from "@/lib/series"
import {
  TIMELINE_START as BASE,
  makeSnapshot,
  reportedTimeline as realTimeline,
  sampleRun as run,
  snapshotAt,
} from "@/test/fixtures"

describe("toChartPoints", () => {
  it("maps each snapshot's metrics onto one numeric point", () => {
    const [point] = toChartPoints([snapshotAt(0)])

    expect(point).toEqual({
      time: BASE,
      cpu: 7.5,
      memory: 23.4,
      disk: 1.3,
      download: 1.874,
      upload: 0.0123,
    })
  })

  it("sorts samples chronologically whatever order they arrive in", () => {
    const points = toChartPoints([snapshotAt(12), snapshotAt(0), snapshotAt(18), snapshotAt(6)])

    expect(points.map((point) => point.time)).toEqual([0, 6, 12, 18].map((s) => BASE + s * 1000))
  })

  it("keeps a steady run as one continuous series with no gap points", () => {
    const points = toChartPoints(run(0, 40), 100)

    expect(points).toHaveLength(40)
    expect(points.every((point) => point.cpu !== null && point.disk !== null)).toBe(true)
  })

  it("keeps null throughput (an agent's first sample) as null", () => {
    const network = { ...makeSnapshot().network, elapsed_seconds: null, upload_mb_s: null, download_mb_s: null }
    const points = toChartPoints([snapshotAt(0, { network }), snapshotAt(6), snapshotAt(12)])

    expect(points[0].download).toBeNull()
    expect(points[0].upload).toBeNull()
    expect(points[1].download).toBe(1.874)
  })

  it("inserts a null point where the agent stopped reporting inside the window", () => {
    // Every 6 s, then a 60 s outage between 18 s and 78 s.
    const points = toChartPoints([0, 6, 12, 18, 78, 84].map((s) => snapshotAt(s)), 100)

    expect(points).toHaveLength(7)
    expect(points[4]).toMatchObject({ cpu: null, memory: null, disk: null, download: null, upload: null })
    expect(points[4].time).toBe(BASE + 48_000)
  })

  describe("selected sample window (the reported bug)", () => {
    it("drops samples from an earlier agent run hours before the window", () => {
      const history = realTimeline(64) // 73 samples, as the API returned them
      const points = toChartPoints(history, 100)

      // 100 samples x 6 s = a 10-minute window: only the current run is inside it.
      expect(points).toHaveLength(64)
      expect(points.some((point) => point.cpu === null)).toBe(false)
      const spanMinutes = (points.at(-1)!.time - points[0].time) / 60_000
      expect(spanMinutes).toBeCloseTo(6.3, 1)
    })

    it("without a window the old samples stretch the time axis over 14.5 hours", () => {
      // The behaviour before the fix, kept as a documented contrast.
      const points = toChartPoints(realTimeline(64))
      const spanHours = (points.at(-1)!.time - points[0].time) / 3_600_000

      expect(spanHours).toBeGreaterThan(14.5)
    })

    it("a larger window still only covers limit x interval", () => {
      const history = [...run(0, 50), ...run(300 + 50 * 6, 200)] // 5-min pause, then 200 samples
      expect(toChartPoints(history, 100)).toHaveLength(101) // 100 intervals back from newest
      expect(toChartPoints(history, 1000).filter((p) => p.cpu === null)).toHaveLength(1) // pause shown as a gap
    })
  })
})

describe("typicalIntervalMs", () => {
  it("is the median gap, unaffected by one long outage", () => {
    expect(typicalIntervalMs(toChartPoints(realTimeline(64)).filter((p) => p.cpu !== null))).toBe(6000)
  })

  it("is undefined for fewer than two points", () => {
    expect(typicalIntervalMs([])).toBeUndefined()
  })
})

describe("spreadLabels", () => {
  it("leaves labels that are already far apart where they are", () => {
    expect(spreadLabels([20, 100], 13, 0, 200)).toEqual([20, 100])
  })

  it("pushes overlapping labels apart, keeping their order", () => {
    // Download and upload ending at almost the same value (the reported overlap).
    const [download, upload] = spreadLabels([150, 151], 13, 0, 200)

    expect(upload - download).toBeGreaterThanOrEqual(13)
    expect(download).toBeLessThanOrEqual(150)
  })

  it("keeps labels inside the plot area at the bottom edge", () => {
    const positions = spreadLabels([199, 200], 13, 0, 200)

    expect(Math.max(...positions)).toBeLessThanOrEqual(200)
    expect(Math.abs(positions[0] - positions[1])).toBeGreaterThanOrEqual(13)
  })
})
