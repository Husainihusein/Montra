import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { GENERATED_WARNING_GUIDANCE } from "@/test/guidance-fixture"

import { InterpretationBlock, MeasuredBlock, PossibleCause } from "./explanation"

const stages = GENERATED_WARNING_GUIDANCE.guidance!

describe("explanation blocks", () => {
  it("shows measured values exactly as the API returned them", () => {
    render(<MeasuredBlock values={stages.understand.measured} />)

    const block = screen.getByRole("region", { name: "Measured" })
    expect(within(block).getByText("From this finding's stored measurements.")).toBeInTheDocument()
    const labels = within(block).getAllByRole("term").map((term) => term.textContent)
    const values = within(block).getAllByRole("definition").map((value) => value.textContent)
    expect(labels).toEqual(stages.understand.measured.map((value) => value.label))
    expect(values).toEqual(["1.5 per cpu", "1.5 per cpu", "8 cpus", "rising"])
  })

  it("says a missing value is not available, never zero", () => {
    render(<MeasuredBlock values={[{ ...stages.understand.measured[0], value: null }]} />)

    expect(screen.getByRole("definition")).toHaveTextContent("Not available")
  })

  it("says when there is nothing measured", () => {
    render(<MeasuredBlock values={[]} />)

    expect(screen.getByText("No measurements to show.")).toBeInTheDocument()
  })

  it("labels interpretation separately from measurements", () => {
    render(<InterpretationBlock paragraphs={stages.understand.meaning} />)

    const block = screen.getByRole("region", { name: "Interpretation" })
    for (const paragraph of stages.understand.meaning) expect(within(block).getByText(paragraph)).toBeInTheDocument()
  })

  it("labels a hypothesis as an unconfirmed possibility, with how to test it", () => {
    const [hypothesis] = stages.interpret.hypotheses
    render(<PossibleCause hypothesis={hypothesis} />)

    const block = screen.getByRole("region", { name: "Possible cause" })
    expect(within(block).getByText(/Not confirmed/)).toBeInTheDocument()
    expect(within(block).getByText(hypothesis.statement)).toBeInTheDocument()
    expect(within(block).getByText("How to confirm it")).toBeInTheDocument()
    expect(within(block).getByText("How to rule it out")).toBeInTheDocument()
    expect(within(block).getAllByRole("listitem")).toHaveLength(hypothesis.confirm.length + hypothesis.rule_out.length)
  })
})
