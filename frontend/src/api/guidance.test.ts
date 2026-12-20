import { describe, expect, it, vi } from "vitest"

import { ApiError } from "@/api/client"
import { getFindingGuidance } from "@/api/guidance"
import { jsonResponse } from "@/test/fixtures"
import { REAL_OK_GUIDANCE } from "@/test/guidance-fixture"

function mockFetch(response: () => Response) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    void input
    return response()
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

describe("guidance API", () => {
  it("requests a finding's guidance by investigation id and finding database id", async () => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_OK_GUIDANCE))

    const guidance = await getFindingGuidance(2, 16)

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/investigations/2/findings/16/guidance")
    expect(guidance.finding_id).toBe(16)
    expect(guidance.guidance?.variant).toBe("within-capacity")
  })

  it("reports a finding that is not part of the investigation as a 404", async () => {
    mockFetch(() => jsonResponse({ detail: "Finding not found in this investigation." }, 404))

    const error = await getFindingGuidance(2, 999).catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 404, message: "Finding not found in this investigation." })
  })
})
