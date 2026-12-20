import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { renderHook, waitFor } from "@testing-library/react"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

import { isLessonKey, useLesson, useLessons } from "@/hooks/use-lessons"
import { jsonResponse } from "@/test/fixtures"
import { REAL_LESSONS, REAL_LOAD_AVERAGE_LESSON } from "@/test/lesson-fixture"

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } })
  return ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

function mockFetch(handler: () => Response) {
  const fetchMock = vi.fn(async () => handler())
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

describe("lesson hooks", () => {
  it("fetches a lesson once and keeps it", async () => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_LOAD_AVERAGE_LESSON))
    const wrapper = setup()

    const first = renderHook(() => useLesson("load-average"), { wrapper })
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true))
    renderHook(() => useLesson("load-average"), { wrapper })

    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it.each([undefined, "", "Load_Average", "../etc", "a".repeat(65)])("does not request a key no lesson can have (%s)", (key) => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_LOAD_AVERAGE_LESSON))

    const { result } = renderHook(() => useLesson(key), { wrapper: setup() })

    expect(isLessonKey(key)).toBe(false)
    expect(result.current.fetchStatus).toBe("idle")
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("does not retry an unknown lesson", async () => {
    const fetchMock = mockFetch(() => jsonResponse({ detail: "Lesson not found." }, 404))

    const { result } = renderHook(() => useLesson("no-such-lesson"), { wrapper: setup() })

    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("lists the lessons", async () => {
    mockFetch(() => jsonResponse(REAL_LESSONS))

    const { result } = renderHook(() => useLessons(), { wrapper: setup() })

    await waitFor(() => expect(result.current.data).toHaveLength(14))
  })
})
