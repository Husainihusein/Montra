import { describe, expect, it } from "vitest"

import type { GuidedStages } from "@/api/types"
import { hasInterpretation, showsResolve } from "@/lib/guidance"
import { GENERATED_WARNING_GUIDANCE } from "@/test/guidance-fixture"

const stages = GENERATED_WARNING_GUIDANCE.guidance!
const withActions = stages.resolve!
const summaryOnly: GuidedStages["resolve"] = { summary: "Usually nothing to fix.", actions: [] }

describe("showsResolve", () => {
  it("never shows a remedy for a healthy finding", () => {
    expect(showsResolve("ok", withActions)).toBe(false)
    expect(showsResolve("ok", summaryOnly)).toBe(false)
  })

  it("shows info and unknown even without actions, since their summary sets expectations", () => {
    expect(showsResolve("info", summaryOnly)).toBe(true)
    expect(showsResolve("unknown", summaryOnly)).toBe(true)
  })

  it("shows warnings and critical findings with actions", () => {
    expect(showsResolve("warning", withActions)).toBe(true)
    expect(showsResolve("critical", withActions)).toBe(true)
    expect(showsResolve("warning", summaryOnly)).toBe(false)
  })

  it("shows nothing without resolve content", () => {
    for (const status of ["critical", "warning", "info", "ok", "unknown"] as const) expect(showsResolve(status, null)).toBe(false)
  })
})

describe("hasInterpretation", () => {
  it("is true with steps, hypotheses or limitations, and false with none", () => {
    expect(hasInterpretation(stages)).toBe(true)
    const empty: GuidedStages = { ...stages, investigate: [], interpret: { hypotheses: [], limitations: [] } }
    expect(hasInterpretation(empty)).toBe(false)
    expect(hasInterpretation({ ...empty, interpret: { hypotheses: [], limitations: ["L"] } })).toBe(true)
  })
})
