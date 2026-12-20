import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import type { ResolvedAction } from "@/api/types"
import { NOT_EXECUTED_NOTE } from "@/lib/guidance"
import { GENERATED_WARNING_GUIDANCE } from "@/test/guidance-fixture"

import { ActionCard } from "./action-card"

const actions = Object.fromEntries(GENERATED_WARNING_GUIDANCE.guidance!.resolve!.actions.map((action) => [action.id, action]))

function card(action: ResolvedAction) {
  render(<ActionCard action={action} />)
  return screen.getByRole("article", { name: action.title })
}

describe("ActionCard", () => {
  it("presents a runtime change as a temporary example, never as something to copy", () => {
    const renice = card(actions["lower-priority"])

    expect(within(renice).getByText("Temporary change")).toBeInTheDocument()
    expect(within(renice).getByText(/lost when that process exits; no configuration is saved/)).toBeInTheDocument()
    const example = within(renice).getByRole("region", { name: "Example only" })
    expect(within(example).getByText("renice --priority 10 -p {pid}")).toBeInTheDocument()
    expect(within(example).getByText(/There is deliberately no copy button/)).toBeInTheDocument()
    expect(within(example).queryByRole("button")).toBeNull()
    expect(within(renice).queryByRole("button", { name: /renice/ })).toBeNull()
    expect(within(example).getByText(/the process ID you identified/)).toBeInTheDocument()
  })

  it("lays out when it fits, prerequisites, risks, side effects, rollback and verification", () => {
    const action = actions["lower-priority"]
    const renice = card(action)

    expect(within(renice).getByRole("region", { name: "When this fits" })).toHaveTextContent(action.when)
    for (const name of ["Before you start", "Risks", "Side effects"]) {
      expect(within(within(renice).getByRole("region", { name })).getAllByRole("listitem").length).toBeGreaterThan(0)
    }
    expect(within(renice).getByRole("region", { name: "How to undo it" })).toHaveTextContent(/needs root/)
    const verify = within(renice).getByRole("region", { name: "How to check it worked" })
    // Verification uses read-only lesson commands, which can be copied.
    expect(within(verify).getByRole("button", { name: "Copy command: pidstat -u 1 5" })).toBeInTheDocument()
  })

  it("says Montra never runs an action", () => {
    for (const action of Object.values(actions)) {
      const { unmount } = render(<ActionCard action={action} />)
      expect(within(screen.getByRole("article", { name: action.title })).getByText(NOT_EXECUTED_NOTE)).toBeInTheDocument()
      unmount()
    }
  })

  it("describes a disruptive action in prose only", () => {
    const stop = card(actions["stop-runaway-process"])

    expect(within(stop).getByText("Disruptive")).toBeInTheDocument()
    expect(within(stop).queryByRole("region", { name: "Example only" })).toBeNull()
    expect(within(stop).getByText(/No command is given for this on purpose/)).toBeInTheDocument()
    expect(within(stop).getByRole("region", { name: "Risks" })).toHaveTextContent(/take a service down/)
  })

  it("shows advice without a command or rollback", () => {
    const plan = card(actions["plan-capacity"])

    expect(within(plan).getByText("Advice")).toBeInTheDocument()
    expect(within(plan).queryByRole("region", { name: "Example only" })).toBeNull()
    expect(within(plan).queryByRole("region", { name: "How to undo it" })).toBeNull()
    expect(within(plan).queryByRole("region", { name: "Risks" })).toBeNull()
  })
})
