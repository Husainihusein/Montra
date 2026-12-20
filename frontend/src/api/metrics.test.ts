import { afterEach, describe, expect, it, vi } from "vitest"

import { getMetricSeries, isSeriesMetric } from "@/api/metrics"
import type { MetricSeriesResponse } from "@/api/types"
import { jsonResponse } from "@/test/fixtures"

function mockFetch(body: unknown, status = 200) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    void input
    return jsonResponse(body, status)
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

const RAW: MetricSeriesResponse = {
  hostname: "web-01",
  start: "2026-12-19T10:00:00Z",
  end: "2026-12-19T10:15:00Z",
  resolution: "raw",
  bucket_seconds: null,
  expected_interval_seconds: 6,
  expected_samples: 150,
  samples: 1,
  metrics: [{ name: "cpu_usage_percent", unit: "%", derived: false, available: 1 }],
  points: [{ timestamp: "2026-12-19T10:00:03.412817Z", snapshot_id: 9, values: { cpu_usage_percent: 42.1 } }],
  gaps: [],
  gap_count: 0,
  total_gap_seconds: 0,
  gaps_truncated: false,
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("getMetricSeries", () => {
  it("repeats metric once per metric and omits max_points by default", async () => {
    const fetchMock = mockFetch(RAW)

    const result = await getMetricSeries({
      hostname: "web-01",
      metrics: ["cpu_usage_percent", "disk_iops"],
      start: "2026-12-19T10:00:00Z",
      end: "2026-12-19T10:15:00Z",
    })

    expect(fetchMock.mock.calls[0][0]).toBe(
      "/api/v1/metrics/series?hostname=web-01&metric=cpu_usage_percent&metric=disk_iops" +
        "&start=2026-12-19T10%3A00%3A00Z&end=2026-12-19T10%3A15%3A00Z",
    )
    expect(result).toEqual(RAW)
  })

  it("encodes + in timezone offsets and sends max_points", async () => {
    const fetchMock = mockFetch(RAW)

    await getMetricSeries({
      hostname: "web 1",
      metrics: ["load_1"],
      start: "2026-12-19T18:00:00+08:00",
      end: "2026-12-19T18:15:00+08:00",
      maxPoints: 200,
    })

    const url = new URL(fetchMock.mock.calls[0][0] as string, "http://localhost")
    expect(url.searchParams.get("start")).toBe("2026-12-19T18:00:00+08:00")
    expect(url.searchParams.get("hostname")).toBe("web 1")
    expect(url.searchParams.get("max_points")).toBe("200")
    expect(String(fetchMock.mock.calls[0][0])).toContain("%2B08%3A00")
  })

  it("narrows the response by resolution", async () => {
    mockFetch(RAW)

    const result = await getMetricSeries({ hostname: "web-01", metrics: ["cpu_usage_percent"], start: RAW.start, end: RAW.end })

    if (result.resolution === "raw") {
      expect(result.points[0].snapshot_id).toBe(9)
    } else {
      expect.unreachable("expected a raw series")
    }
  })
})

describe("isSeriesMetric", () => {
  it.each(["cpu_usage_percent", "disk_iops", "disk_mb_s", "load_1"])("accepts %s", (name) => {
    expect(isSeriesMetric(name)).toBe(true)
  })

  it.each(["network_interfaces", "network_bytes_sent", "load_1_per_core", "toString", "", null, undefined])(
    "rejects %s",
    (name) => {
      expect(isSeriesMetric(name)).toBe(false)
    },
  )
})
