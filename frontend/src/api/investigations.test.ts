import { describe, expect, it, vi } from "vitest"

import { ApiError, NetworkError } from "@/api/client"
import {
  createInvestigation,
  creationMayHaveSucceeded,
  getInvestigation,
  listInvestigations,
} from "@/api/investigations"
import { jsonResponse, makeInvestigation } from "@/test/fixtures"
import { REAL_INVESTIGATION } from "@/test/investigation-fixture"

function mockFetch(response: () => Response) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    void input
    void init
    return response()
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

describe("investigations API", () => {
  it("creates an investigation with a POST of the request", async () => {
    const fetchMock = mockFetch(() => jsonResponse(makeInvestigation(), 201))

    const result = await createInvestigation({ hostname: "montra-dev", scope: "cpu", window_minutes: 60 })

    expect(result.id).toBe(REAL_INVESTIGATION.id)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe("/api/v1/investigations")
    expect(init.method).toBe("POST")
    expect(JSON.parse(init.body as string)).toEqual({ hostname: "montra-dev", scope: "cpu", window_minutes: 60 })
  })

  it("lists without parameters by default and encodes the host name", async () => {
    const fetchMock = mockFetch(() => jsonResponse([]))

    await listInvestigations()
    await listInvestigations({ hostname: "web 1&x=y", limit: 5 })

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/investigations")
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/investigations?hostname=web+1%26x%3Dy&limit=5")
  })

  it("fetches one investigation by id", async () => {
    const fetchMock = mockFetch(() => jsonResponse(makeInvestigation()))

    await getInvestigation(2)

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/investigations/2")
  })

  it("treats only a lost connection as a possibly created investigation", () => {
    expect(creationMayHaveSucceeded(new NetworkError())).toBe(true)
    expect(creationMayHaveSucceeded(new ApiError(422, "bad"))).toBe(false)
    expect(creationMayHaveSucceeded(new ApiError(500, "failed"))).toBe(false)
  })
})

describe("investigation types against a real backend response", () => {
  // TypeScript checks the fixture's shape; these pin the field sets so a backend change that
  // adds or removes a field is noticed here as well as by the typecheck.
  it("has exactly the backend's response fields", () => {
    expect(Object.keys(REAL_INVESTIGATION).sort()).toEqual(
      [
        "completed_at", "engine_version", "evidence_summary", "findings", "hostname", "id", "overall_status",
        "requested_at", "scope", "status", "status_counts", "window_end", "window_start",
      ].sort(),
    )
    expect(Object.keys(REAL_INVESTIGATION.status_counts).sort()).toEqual(["critical", "info", "ok", "unknown", "warning"])
    for (const finding of REAL_INVESTIGATION.findings) {
      expect(Object.keys(finding).sort()).toEqual(
        ["category", "evidence_refs", "lesson_key", "observations", "reasoning", "rule_id", "rule_version", "status", "summary", "title"].sort(),
      )
      for (const check of finding.reasoning) {
        expect(Object.keys(check).sort()).toEqual(["description", "id", "metric", "operator", "passed", "threshold", "value"])
      }
      for (const observation of finding.observations) {
        expect(Object.keys(observation).sort()).toEqual(["aggregation", "key", "label", "metric", "unit", "value"])
      }
      for (const ref of finding.evidence_refs) {
        expect(Object.keys(ref).sort()).toEqual(
          ["end", "kind", "metric", "name", "note", "path", "snapshot_id", "start", "timestamp", "value"],
        )
      }
    }
  })

  it("contains no real host name", () => {
    expect(JSON.stringify(REAL_INVESTIGATION)).not.toMatch(/LAPTOP/i)
    expect(REAL_INVESTIGATION.hostname).toBe("montra-dev")
  })
})
