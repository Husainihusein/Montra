import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { renderHook, waitFor } from "@testing-library/react"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

import { guidanceKeys, useFindingGuidance } from "@/hooks/use-guidance"
import { investigationKeys } from "@/hooks/use-investigations"
import { jsonResponse } from "@/test/fixtures"
import { REAL_OK_GUIDANCE } from "@/test/guidance-fixture"

/** Retries left to the hook (as in the app), without the delay between attempts. */
function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } })
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
  return { client, wrapper }
}

function mockFetch(handler: () => Response) {
  const fetchMock = vi.fn(async () => handler())
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

describe("useFindingGuidance", () => {
  it("fetches a finding's guidance once and keeps it", async () => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_OK_GUIDANCE))
    const { wrapper } = setup()

    const first = renderHook(() => useFindingGuidance(2, 16), { wrapper })
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true))
    const second = renderHook(() => useFindingGuidance(2, 16), { wrapper })

    expect(second.result.current.data?.finding_id).toBe(16)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0]).toEqual(["/api/v1/investigations/2/findings/16/guidance", expect.anything()])
  })

  it("keeps guidance under its investigation, so it is grouped with it in the cache", () => {
    expect(guidanceKeys.finding(2, 16).slice(0, 3)).toEqual([...investigationKeys.detail(2)])
  })

  it.each([
    [undefined, 16],
    [2, undefined],
    [0, 16],
    [2, -1],
    [2, 1.5],
  ])("does not request invalid ids (%s, %s)", (investigationId, findingId) => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_OK_GUIDANCE))
    const { wrapper } = setup()

    const { result } = renderHook(() => useFindingGuidance(investigationId, findingId), { wrapper })

    expect(result.current.fetchStatus).toBe("idle")
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("does not retry a 404: the finding is not part of the investigation", async () => {
    const fetchMock = mockFetch(() => jsonResponse({ detail: "Finding not found in this investigation." }, 404))
    const { wrapper } = setup()

    const { result } = renderHook(() => useFindingGuidance(2, 999), { wrapper })

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("retries server errors twice", async () => {
    const fetchMock = mockFetch(() => jsonResponse({ detail: "boom" }, 500))
    const { wrapper } = setup()

    const { result } = renderHook(() => useFindingGuidance(2, 16), { wrapper })

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })
})
