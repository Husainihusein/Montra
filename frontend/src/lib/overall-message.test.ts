import { describe, expect, it } from "vitest"

import type { InvestigationStatus } from "@/api/types"
import { overallMessage } from "@/lib/overall-message"
import { makeFinding, makeInvestigation } from "@/test/fixtures"

function investigation(overall: InvestigationStatus, statuses: InvestigationStatus[], engine = "1.2.0") {
  const findings = [
    makeFinding({ rule_id: "evidence.coverage", category: "evidence", status: "warning" }),
    ...statuses.map((status, index) => makeFinding({ rule_id: `rule.${index}`, status })),
  ]
  return makeInvestigation({ overall_status: overall, engine_version: engine, findings })
}

describe("overall message", () => {
  it.each<[InvestigationStatus, InvestigationStatus[], string]>([
    ["critical", ["critical", "warning", "ok"], "Needs attention: 1 critical and 1 warning findings."],
    ["warning", ["warning", "ok", "unknown"], "Needs attention: 1 warning finding. 1 finding couldn't be evaluated."],
    ["info", ["info", "info", "ok"], "No problems found, but 2 findings are worth knowing."],
    ["unknown", ["unknown", "unknown"], "Montra couldn't judge this host's health for this window: none of the 2 health findings could be evaluated."],
    ["unknown", ["ok", "ok", "unknown"], "Montra can't call this host healthy: 1 of 3 health findings couldn't be evaluated. The others found no problems."],
    ["ok", ["ok", "ok"], "No problems found in 2 health findings."],
  ])("stored %s with %j", (overall, statuses, message) => {
    expect(overallMessage(investigation(overall, statuses))).toBe(message)
  })

  it("does not count the evidence finding (its warning is about the data, not the host)", () => {
    expect(overallMessage(investigation("ok", ["ok"]))).toBe("No problems found in 1 health finding.")
  })

  it("explains an older engine's stored OK with unknowns, without recalculating it", () => {
    const message = overallMessage(investigation("ok", ["ok", "unknown", "unknown"], "1.1.1"))

    expect(message).toBe(
      "Stored as OK by engine 1.1.1, which reported OK even when some findings couldn't be evaluated. " +
        "Here 2 of 3 health findings couldn't be evaluated; the other 1 found no problems.",
    )
    expect(message).not.toMatch(/would be unknown/i)
  })

  it("never calls a result with unknowns healthy", () => {
    for (const overall of ["unknown", "info", "warning"] as const) {
      expect(overallMessage(investigation(overall, [overall === "unknown" ? "ok" : overall, "unknown"]))).toMatch(/couldn't (be evaluated|judge)/)
    }
  })
})
