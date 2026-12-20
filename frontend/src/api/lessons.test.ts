import { describe, expect, it, vi } from "vitest"

import { ApiError } from "@/api/client"
import { getLesson, listLessons } from "@/api/lessons"
import { jsonResponse } from "@/test/fixtures"
import { REAL_LESSONS, REAL_LOAD_AVERAGE_LESSON } from "@/test/lesson-fixture"

function mockFetch(response: () => Response) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    void input
    return response()
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

describe("lessons API", () => {
  it("lists the lessons", async () => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_LESSONS))

    const lessons = await listLessons()

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/lessons")
    expect(lessons).toHaveLength(14)
  })

  it("fetches one lesson by key", async () => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_LOAD_AVERAGE_LESSON))

    const lesson = await getLesson("load-average")

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/lessons/load-average")
    expect(lesson.title).toBe("Load average")
  })

  it("encodes the key and reports an unknown lesson as a 404", async () => {
    const fetchMock = mockFetch(() => jsonResponse({ detail: "Lesson not found." }, 404))

    const error = await getLesson("a/b?c").catch((caught: unknown) => caught)

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/lessons/a%2Fb%3Fc")
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 404, message: "Lesson not found." })
  })
})
