import { describe, expect, it } from "vitest"

import type { Check, InvestigationStatus } from "@/api/types"
import {
  categoryStatus,
  checkOutcome,
  defaultFinding,
  formatObservation,
  groupFindings,
  hasMissingEvidence,
  healthFindings,
  missingEvidence,
} from "@/lib/findings"
import { makeFinding } from "@/test/fixtures"
import { REAL_INVESTIGATION } from "@/test/investigation-fixture"

const finding = (rule_id: string, status: InvestigationStatus, category: "cpu" | "memory" | "disk" | "network" = "cpu") =>
  makeFinding({ rule_id, status, category })

const check = (overrides: Partial<Check>): Check => ({
  id: "x", description: "d", metric: null, operator: ">=", value: 1, threshold: 1, passed: true, ...overrides,
})

describe("grouping", () => {
  it("groups by meaning in priority order and keeps the backend order inside a group", () => {
    const groups = groupFindings([
      finding("a", "ok"), finding("b", "unknown"), finding("c", "warning"), finding("d", "critical"), finding("e", "info"), finding("f", "warning"),
    ])

    expect(groups.map((group) => [group.title, group.findings.map((f) => f.rule_id)])).toEqual([
      ["Needs attention", ["c", "d", "f"]],
      ["Worth knowing", ["e"]],
      ["Couldn't evaluate", ["b"]],
      ["Healthy", ["a"]],
    ])
  })

  it("leaves out empty groups", () => {
    expect(groupFindings([finding("a", "ok")]).map((group) => group.id)).toEqual(["healthy"])
  })

  it("excludes the evidence finding from the health findings", () => {
    expect(healthFindings(REAL_INVESTIGATION.findings).some((f) => f.category === "evidence")).toBe(false)
  })
})

describe("category status", () => {
  it("uses the overall priority, so unknown outranks ok", () => {
    const findings = [finding("a", "ok", "disk"), finding("b", "unknown", "disk"), finding("c", "info", "cpu"), finding("d", "unknown", "cpu")]

    expect(categoryStatus(findings, "disk")).toBe("unknown")
    expect(categoryStatus(findings, "cpu")).toBe("info")
    expect(categoryStatus(findings, "network")).toBeUndefined()
  })
})

describe("default selection", () => {
  it("prefers a finding that needs attention, then an unknown one, then the first", () => {
    expect(defaultFinding([finding("a", "ok"), finding("b", "unknown"), finding("c", "warning")])?.rule_id).toBe("c")
    expect(defaultFinding([finding("a", "ok"), finding("b", "info"), finding("c", "unknown")])?.rule_id).toBe("c")
    expect(defaultFinding([finding("a", "info"), finding("b", "ok")])?.rule_id).toBe("a")
    expect(defaultFinding([])).toBeUndefined()
  })
})

describe("observation values", () => {
  it.each([
    [{ value: null, unit: "%" }, "Not available"],
    [{ value: null, unit: null }, "Not available"],
    [{ value: 0.987, unit: "fraction" }, "98.7%"],
    [{ value: 45.6, unit: "%" }, "45.6%"],
    [{ value: 2.48, unit: "GB" }, "2.48 GB"],
    [{ value: 148, unit: "samples" }, "148 samples"],
    [{ value: 1_000_000, unit: "inodes" }, "1,000,000 inodes"],
    [{ value: 0.06, unit: "per cpu" }, "0.06 per cpu"],
    [{ value: 0.4, unit: null }, "0.4"],
    [{ value: "sdd", unit: null }, "sdd"],
  ] as const)("%j -> %s", (observation, text) => {
    expect(formatObservation(observation)).toBe(text)
  })

  it("never turns a missing value into zero", () => {
    expect(formatObservation({ value: null, unit: "MB/s" })).not.toMatch(/0/)
  })
})

describe("check outcomes", () => {
  it("answers whether the condition was met, or that it could not be evaluated", () => {
    expect(checkOutcome(check({ passed: true }))).toBe("yes")
    expect(checkOutcome(check({ passed: false }))).toBe("no")
    expect(checkOutcome(check({ passed: null, value: null }))).toBe("not-evaluated")
  })
})

describe("missing evidence", () => {
  it("names the metrics without enough data, with values received and needed", () => {
    const inodes = REAL_INVESTIGATION.findings.find((f) => f.rule_id === "disk.inodes")!

    expect(missingEvidence(inodes).insufficient).toEqual([
      {
        metric: "disk_inodes_usage_percent",
        received: 0,
        needed: 75,
        requirement: "At least 10 values covering at least 50% of the 150 expected samples",
      },
    ])
  })

  it("lists conditions that could not be evaluated in an otherwise evaluated finding", () => {
    const memory = REAL_INVESTIGATION.findings.find((f) => f.rule_id === "memory.pressure")!
    const missing = missingEvidence(memory)

    expect(memory.status).toBe("ok")
    expect(missing.insufficient).toEqual([])
    expect(missing.notEvaluated.map((c) => c.id)).toEqual(["swap_in.active_fraction"])
    expect(hasMissingEvidence(missing)).toBe(true)
  })

  it("lists observations without a value", () => {
    const missing = missingEvidence(
      makeFinding({ observations: [{ key: "gap.max", metric: null, label: "Largest gap", value: null, unit: "s", aggregation: "max" }], reasoning: [] }),
    )

    expect(missing.unavailable.map((o) => o.label)).toEqual(["Largest gap"])
  })

  it("reports nothing missing for a fully evaluated finding", () => {
    const load = REAL_INVESTIGATION.findings.find((f) => f.rule_id === "cpu.load")!

    expect(hasMissingEvidence(missingEvidence(load))).toBe(false)
  })
})
