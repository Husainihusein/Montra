import { describe, expect, it } from "vitest"

import { ApiError, NetworkError } from "@/api/client"
import { isClientError, retryUnlessClientError, retryUnlessNotFound } from "@/lib/query-client"

describe("retryUnlessClientError", () => {
  it.each([400, 404, 409, 422, 429])("never retries a %s answer", (status) => {
    expect(isClientError(new ApiError(status, "refused"))).toBe(true)
    expect(retryUnlessClientError(0, new ApiError(status, "refused"))).toBe(false)
  })

  it.each([
    ["a server error", new ApiError(500, "boom")],
    ["a gateway error", new ApiError(503, "unavailable")],
    ["a network failure", new NetworkError()],
  ])("retries %s twice", (_, error) => {
    expect([0, 1, 2].map((failures) => retryUnlessClientError(failures, error))).toEqual([true, true, false])
  })

  it("leaves the app-wide rule unchanged: everything but 404 is retried", () => {
    expect(retryUnlessNotFound(0, new ApiError(422, "refused"))).toBe(true)
    expect(retryUnlessNotFound(0, new ApiError(404, "gone"))).toBe(false)
  })
})
