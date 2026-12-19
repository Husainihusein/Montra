import { describe, expect, it, vi } from "vitest"

import { ApiError, NetworkError, getJson, isNotFound, postJson } from "@/api/client"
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

describe("postJson", () => {
  it("sends a JSON body with POST and returns the parsed response", async () => {
    const fetchMock = mockFetch(async () => jsonResponse({ id: 7 }, 201))

    await expect(postJson("/api/v1/investigations", { hostname: "montra-dev" })).resolves.toEqual({ id: 7 })

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe("/api/v1/investigations")
    expect(init.method).toBe("POST")
    expect(init.headers).toMatchObject({ "Content-Type": "application/json" })
    expect(JSON.parse(init.body as string)).toEqual({ hostname: "montra-dev" })
  })

  it("turns FastAPI validation errors into readable messages and field errors, without the input", async () => {
    mockFetch(async () =>
      jsonResponse(
        {
          detail: [
            { type: "greater_than_equal", loc: ["body", "window_minutes"], msg: "Input should be greater than or equal to 5", input: 2, ctx: { ge: 5 } },
            { type: "string_too_short", loc: ["body", "hostname"], msg: "String should have at least 1 character", input: "secret-ish" },
          ],
        },
        422,
      ),
    )

    const error = await postJson("/x", {}).catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      message: "Window minutes: Input should be greater than or equal to 5; Hostname: String should have at least 1 character",
      fieldErrors: [
        { field: "window_minutes", message: "Input should be greater than or equal to 5" },
        { field: "hostname", message: "String should have at least 1 character" },
      ],
    })
    expect((error as ApiError).message).not.toContain("secret-ish")
    expect(JSON.stringify((error as ApiError).fieldErrors)).not.toContain("secret-ish")
  })

  it("reads a 422 whose detail is a plain string (window_end in the future)", async () => {
    mockFetch(async () => jsonResponse({ detail: "window_end cannot be in the future." }, 422))

    await expect(postJson("/x", {})).rejects.toMatchObject({
      status: 422,
      message: "window_end cannot be in the future.",
      fieldErrors: [],
    })
  })

  it("keeps a body-level validation error without a field name", async () => {
    mockFetch(async () => jsonResponse({ detail: [{ loc: ["body"], msg: "Field required" }] }, 422))

    await expect(postJson("/x", {})).rejects.toMatchObject({
      message: "Field required",
      fieldErrors: [{ field: "", message: "Field required" }],
    })
  })

  it("falls back to the status text for an unrecognised error body", async () => {
    mockFetch(async () => jsonResponse({ detail: [{ nonsense: true }] }, 422))

    await expect(postJson("/x", {})).rejects.toMatchObject({ status: 422, fieldErrors: [] })
  })

  it("reports 404 and 500 answers as ApiError", async () => {
    mockFetch(async () => jsonResponse({ detail: "No metric snapshots found for host 'x'." }, 404))
    await expect(postJson("/x", {})).rejects.toMatchObject({ status: 404, message: "No metric snapshots found for host 'x'." })

    mockFetch(async () => jsonResponse({ detail: "Could not create the investigation." }, 500))
    await expect(postJson("/x", {})).rejects.toMatchObject({ status: 500 })
  })

  it("reports a failed connection as NetworkError and sends the request only once", async () => {
    const fetchMock = mockFetch(async () => {
      throw new TypeError("Failed to fetch")
    })

    await expect(postJson("/x", {})).rejects.toBeInstanceOf(NetworkError)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("lets a cancellation through unchanged", async () => {
    mockFetch(async () => {
      throw new DOMException("The operation was aborted.", "AbortError")
    })

    await expect(postJson("/x", {})).rejects.toMatchObject({ name: "AbortError" })
  })
})
