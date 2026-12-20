import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { renderHook, waitFor } from "@testing-library/react"
import type { ReactNode } from "react"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { MetricSeriesParams } from "@/api/metrics"
import { SERIES_STALE_TIME_MS, metricKeys, useMetricSeries } from "@/hooks/use-metrics"
import { retryUnlessClientError } from "@/lib/query-client"
import { jsonResponse } from "@/test/fixtures"

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  )
  return { client, wrapper }
}

function mockFetch() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    void input
    return jsonResponse({ resolution: "raw", points: [] })
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

const PARAMS: MetricSeriesParams = {
  hostname: "web-01",
  metrics: ["disk_iops", "cpu_iowait_percent"],
  start: "2026-12-19T10:00:00Z",
  end: "2026-12-19T10:15:00Z",
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("useMetricSeries", () => {
  it("does not request anything without params or metrics", () => {
    const fetchMock = mockFetch()
    const { wrapper } = setup()

    renderHook(() => useMetricSeries(undefined), { wrapper })
    renderHook(() => useMetricSeries({ ...PARAMS, metrics: [] }), { wrapper })

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("shares one cache entry for the same metrics in any order", async () => {
    const fetchMock = mockFetch()
    const { wrapper } = setup()

    const first = renderHook(() => useMetricSeries(PARAMS), { wrapper })
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true))
    const second = renderHook(
      () => useMetricSeries({ ...PARAMS, metrics: ["cpu_iowait_percent", "disk_iops"] }),
      { wrapper },
    )

    expect(second.result.current.isSuccess).toBe(true)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(String(fetchMock.mock.calls[0][0])).toContain("metric=cpu_iowait_percent&metric=disk_iops")
  })

  it("uses a finite stale time, so a past window is fetched again later", async () => {
    mockFetch()
    const { client, wrapper } = setup()

    const { result } = renderHook(() => useMetricSeries(PARAMS), { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))

    const key = metricKeys.series({ ...PARAMS, metrics: ["cpu_iowait_percent", "disk_iops"] })
    const query = client.getQueryCache().find({ queryKey: key })
    expect(SERIES_STALE_TIME_MS).toBe(60_000)
    expect(query?.observers[0]?.options.staleTime).toBe(SERIES_STALE_TIME_MS)
    expect(query?.isStale()).toBe(false)
  })

  it("keeps different windows apart", async () => {
    const fetchMock = mockFetch()
    const { wrapper } = setup()

    const a = renderHook(() => useMetricSeries(PARAMS), { wrapper })
    const b = renderHook(() => useMetricSeries({ ...PARAMS, end: "2026-12-19T10:30:00Z", maxPoints: 100 }), { wrapper })
    await waitFor(() => expect(a.result.current.isSuccess && b.result.current.isSuccess).toBe(true))

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(String(fetchMock.mock.calls[1][0])).toContain("max_points=100")
  })

  describe("retry option", () => {
    // A client that retries everything twice, immediately, as the app's default would.
    function retryingSetup() {
      const client = new QueryClient({ defaultOptions: { queries: { retry: 2, retryDelay: 0 } } })
      const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
      return { wrapper }
    }
    const refuse = () => {
      const fetchMock = vi.fn(async () => jsonResponse({ detail: "bad window" }, 422))
      vi.stubGlobal("fetch", fetchMock)
      return fetchMock
    }

    it("keeps the app-wide retry rule when no option is given", async () => {
      const fetchMock = refuse()
      const { result } = renderHook(() => useMetricSeries(PARAMS), { wrapper: retryingSetup().wrapper })
      await waitFor(() => expect(result.current.isError).toBe(true))
      expect(fetchMock).toHaveBeenCalledTimes(3)
    })

    it("uses the given rule, so a refused request is sent once", async () => {
      const fetchMock = refuse()
      const { result } = renderHook(() => useMetricSeries(PARAMS, { retry: retryUnlessClientError }), {
        wrapper: retryingSetup().wrapper,
      })
      await waitFor(() => expect(result.current.isError).toBe(true))
      expect(fetchMock).toHaveBeenCalledTimes(1)
    })
  })
})
