import { describe, expect, it, vi } from "vitest"

import { ApiError, NetworkError } from "@/api/client"
import {
  createInvestigation,
  creationMayHaveSucceeded,
  getInvestigation,
  isUnreachable,
  listInvestigations,
} from "@/api/investigations"
import { jsonResponse, makeInvestigation } from "@/test/fixtures"
import { worstStatus } from "@/lib/investigation-status"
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

  it("treats a lost connection or a gateway error as a possibly created investigation", () => {
    expect(creationMayHaveSucceeded(new NetworkError())).toBe(true)
    // Vite's proxy answers 502 when it loses the backend, which may be mid-request.
    for (const status of [502, 503, 504]) expect(creationMayHaveSucceeded(new ApiError(status, "gateway"))).toBe(true)
    // The backend's own answers: it stored nothing.
    for (const status of [404, 422, 500]) expect(creationMayHaveSucceeded(new ApiError(status, "no"))).toBe(false)
  })

  it("treats a lost connection or a gateway error as an unreachable backend", () => {
    expect(isUnreachable(new NetworkError())).toBe(true)
    expect(isUnreachable(new ApiError(502, "Bad Gateway"))).toBe(true)
    expect(isUnreachable(new ApiError(500, "failed"))).toBe(false)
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

describe("trimmed real fixture keeps the response's structural variety", () => {
  const findings = REAL_INVESTIGATION.findings
  const checks = findings.flatMap((finding) => finding.reasoning)
  const observations = findings.flatMap((finding) => finding.observations)
  const refs = findings.flatMap((finding) => finding.evidence_refs)
  const kindOf = (value: unknown) => (value === null ? "null" : typeof value)

  it("covers every category and every evidence reference kind", () => {
    expect(new Set(findings.map((finding) => finding.category))).toEqual(new Set(["evidence", "cpu", "memory", "disk", "network"]))
    expect(new Set(refs.map((ref) => ref.kind))).toEqual(new Set(["series", "snapshot", "device", "interface", "window"]))
  })

  it("covers observation values that are numbers, strings and null", () => {
    expect(new Set(observations.map((observation) => kindOf(observation.value)))).toEqual(new Set(["number", "string", "null"]))
  })

  it("covers checks that passed, failed and could not be evaluated", () => {
    expect(new Set(checks.map((check) => check.passed))).toEqual(new Set([true, false, null]))
  })

  it("has status counts and an overall status consistent with its findings", () => {
    const counted = Object.fromEntries(Object.keys(REAL_INVESTIGATION.status_counts).map((status) => [status, 0]))
    for (const finding of findings) counted[finding.status] += 1
    expect(REAL_INVESTIGATION.status_counts).toEqual(counted)
    const health = findings.filter((finding) => finding.category !== "evidence").map((finding) => finding.status)
    expect(REAL_INVESTIGATION.overall_status).toBe(worstStatus(health))
  })
})
