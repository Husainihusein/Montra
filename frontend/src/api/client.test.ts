import { describe, expect, it, vi } from "vitest"

import { ApiError, NetworkError, getJson, isNotFound } from "@/api/client"
import { getLatestSnapshot, getMetricHistory } from "@/api/metrics"
import { retryUnlessNotFound } from "@/lib/query-client"
import { jsonResponse, makeSnapshot } from "@/test/fixtures"

function mockFetch(implementation: (input: RequestInfo | URL) => Promise<Response>) {
  const fetchMock = vi.fn(implementation)
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

describe("getJson", () => {
  it("returns the parsed JSON body", async () => {
    mockFetch(async () => jsonResponse({ status: "ok" }))

    await expect(getJson("/health")).resolves.toEqual({ status: "ok" })
  })

  it("turns a 404 into ApiError with FastAPI's detail message", async () => {
    mockFetch(async () => jsonResponse({ detail: "No metric snapshots found." }, 404))

    const error = await getJson("/api/v1/metrics/latest").catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 404, message: "No metric snapshots found." })
    expect(isNotFound(error)).toBe(true)
  })

  it("keeps the status text when an error body is not JSON", async () => {
    mockFetch(async () => new Response("oops", { status: 500, statusText: "Internal Server Error" }))

    const error = await getJson("/x").catch((caught: unknown) => caught)

    expect(error).toMatchObject({ status: 500, message: "Internal Server Error" })
    expect(isNotFound(error)).toBe(false)
  })

  it("turns a failed connection into NetworkError", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch")
    })

    await expect(getJson("/x")).rejects.toBeInstanceOf(NetworkError)
  })
})

describe("metrics API", () => {
  it("requests /latest without a hostname by default", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(makeSnapshot()))

    await getLatestSnapshot()

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/metrics/latest")
  })

  it("passes hostname and limit as query parameters", async () => {
    const fetchMock = mockFetch(async () => jsonResponse([]))

    await getLatestSnapshot("web 01")
    await getMetricHistory({ limit: 300, hostname: "web 01" })

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/metrics/latest?hostname=web+01")
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/metrics/history?limit=300&hostname=web+01")
  })
})

describe("retryUnlessNotFound", () => {
  it("retries network errors twice but never a 404", () => {
    expect(retryUnlessNotFound(0, new NetworkError())).toBe(true)
    expect(retryUnlessNotFound(1, new NetworkError())).toBe(true)
    expect(retryUnlessNotFound(2, new NetworkError())).toBe(false)
    expect(retryUnlessNotFound(0, new ApiError(404, "No metric snapshots found."))).toBe(false)
  })
})
