import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act, renderHook, waitFor } from "@testing-library/react"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

import { NetworkError } from "@/api/client"
import { creationMayHaveSucceeded } from "@/api/investigations"
import {
  investigationKeys,
  useCreateInvestigation,
  useInvestigation,
  useInvestigations,
} from "@/hooks/use-investigations"
import { createQueryClient } from "@/lib/query-client"
import { jsonResponse, makeInvestigation } from "@/test/fixtures"

function setup(client: QueryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  )
  return { client, wrapper }
}

function mockFetch(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => handler(String(input), init))
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

const posts = (fetchMock: ReturnType<typeof mockFetch>) =>
  fetchMock.mock.calls.filter(([, init]) => init?.method === "POST").length

describe("useInvestigations", () => {
  it("lists a host's recent investigations", async () => {
    const fetchMock = mockFetch(() => jsonResponse([makeInvestigation()]))
    const { wrapper } = setup()

    const { result } = renderHook(() => useInvestigations("montra-dev"), { wrapper })

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/investigations?hostname=montra-dev&limit=20")
  })
})

describe("useInvestigation", () => {
  it("fetches an investigation once and keeps it, since it never changes", async () => {
    const fetchMock = mockFetch(() => jsonResponse(makeInvestigation()))
    const { wrapper } = setup()

    const first = renderHook(() => useInvestigation(2), { wrapper })
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true))
    const second = renderHook(() => useInvestigation(2), { wrapper })

    expect(second.result.current.data?.id).toBe(2)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it.each([undefined, 0, -1, 1.5, Number.NaN])("does not request an invalid id (%s)", (id) => {
    const fetchMock = mockFetch(() => jsonResponse(makeInvestigation()))
    const { wrapper } = setup()

    renderHook(() => useInvestigation(id), { wrapper })

    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe("useCreateInvestigation", () => {
  it("caches the new investigation and refreshes the history list", async () => {
    const created = makeInvestigation({ id: 41 })
    const fetchMock = mockFetch((_url, init) => (init?.method === "POST" ? jsonResponse(created, 201) : jsonResponse([created])))
    const { client, wrapper } = setup()
    const list = renderHook(() => useInvestigations("montra-dev"), { wrapper })
    await waitFor(() => expect(list.result.current.isSuccess).toBe(true))
    const listCalls = () => fetchMock.mock.calls.filter(([url]) => String(url).startsWith("/api/v1/investigations?")).length
    expect(listCalls()).toBe(1)

    const { result } = renderHook(() => useCreateInvestigation(), { wrapper })
    await act(() => result.current.mutateAsync({ hostname: "montra-dev" }))

    expect(client.getQueryData(investigationKeys.detail(41))).toEqual(created)
    await waitFor(() => expect(listCalls()).toBe(2))
    // Opening the result needs no second request.
    renderHook(() => useInvestigation(41), { wrapper })
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/v1/investigations/41")).toBe(false)
  })

  it.each([
    ["a lost connection", () => Promise.reject(new TypeError("Failed to fetch")), true],
    ["a server error", () => jsonResponse({ detail: "Could not create the investigation." }, 500), false],
    ["a validation error", () => jsonResponse({ detail: [{ loc: ["body", "window_minutes"], msg: "too small" }] }, 422), false],
  ] as const)("sends the POST only once after %s, even with the app's retrying client", async (_, answer, uncertain) => {
    const fetchMock = mockFetch((_url, init) => (init?.method === "POST" ? answer() : jsonResponse([])))
    const { wrapper } = setup(createQueryClient())

    const { result } = renderHook(() => useCreateInvestigation(), { wrapper })
    await act(async () => {
      await result.current.mutateAsync({ hostname: "montra-dev" }).catch(() => undefined)
    })

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(posts(fetchMock)).toBe(1)
    expect(creationMayHaveSucceeded(result.current.error)).toBe(uncertain)
    if (uncertain) expect(result.current.error).toBeInstanceOf(NetworkError)
  })

  it("refreshes the history after a lost connection, since the investigation may exist", async () => {
    const fetchMock = mockFetch((_url, init) =>
      init?.method === "POST" ? Promise.reject(new TypeError("Failed to fetch")) : jsonResponse([]),
    )
    const { wrapper } = setup()
    const list = renderHook(() => useInvestigations("montra-dev"), { wrapper })
    await waitFor(() => expect(list.result.current.isSuccess).toBe(true))

    const { result } = renderHook(() => useCreateInvestigation(), { wrapper })
    await act(async () => {
      await result.current.mutateAsync({ hostname: "montra-dev" }).catch(() => undefined)
    })

    await waitFor(() => expect(fetchMock.mock.calls.filter(([, init]) => init?.method !== "POST")).toHaveLength(2))
  })
})
