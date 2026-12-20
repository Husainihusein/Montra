import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import type { LessonCommand, ResolvedCommand } from "@/api/types"
import { COMMAND_PRESENT_NOTE } from "@/lib/guidance"
import { GENERATED_WARNING_GUIDANCE } from "@/test/guidance-fixture"

import { CommandCard } from "./command-card"

const steps = GENERATED_WARNING_GUIDANCE.guidance!.investigate
const vmstat = steps[0].command
const pidstat = steps[1].command

function withCommand(overrides: Partial<LessonCommand>, values: ResolvedCommand["values"] = {}): ResolvedCommand {
  return { lesson: "disk-io", command: { ...vmstat.command, ...overrides }, values }
}

function stubClipboard(writeText: (text: string) => Promise<void>) {
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } })
}

describe("CommandCard", () => {
  it("shows why to run it, the lesson's purpose and the command", () => {
    render(<CommandCard resolved={vmstat} why={steps[0].why} />)

    const card = screen.getByRole("article", { name: "Command: vmstat 1 5" })
    expect(within(card).getByText(/Shows whether tasks are still queuing/)).toBeInTheDocument()
    expect(within(card).getByText(/Separates the two parts of load/)).toBeInTheDocument()
    expect(card.querySelector("pre code")).toHaveTextContent("vmstat 1 5")
  })

  it("always says the output describes the present, not the investigation window", () => {
    render(<CommandCard resolved={vmstat} />)

    expect(screen.getByText(COMMAND_PRESENT_NOTE)).toBeInTheDocument()
  })

  it("copies the command and only copies it", async () => {
    const writeText = vi.fn(async () => {})
    stubClipboard(writeText)
    render(<CommandCard resolved={vmstat} />)

    fireEvent.click(screen.getByRole("button", { name: "Copy command: vmstat 1 5" }))

    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Copied to the clipboard."))
    expect(writeText).toHaveBeenCalledWith("vmstat 1 5")
    expect(screen.getByRole("button", { name: "Copy command: vmstat 1 5" })).toHaveTextContent("Copied")
  })

  it("explains when copying is not possible", async () => {
    stubClipboard(async () => {
      throw new Error("denied")
    })
    render(<CommandCard resolved={vmstat} />)

    fireEvent.click(screen.getByRole("button", { name: /Copy command/ }))

    expect(await screen.findByText(/Couldn't copy. Select the command and copy it yourself./)).toBeInTheDocument()
  })

  it("fills in the finding's subject and says where it came from", () => {
    render(<CommandCard resolved={withCommand({ template: "iostat -x 1 3 {device}", placeholders: ["device"] }, { device: "sdd" })} />)

    expect(screen.getByRole("button", { name: "Copy command: iostat -x 1 3 sdd" })).toBeInTheDocument()
    expect(screen.getByText(/is named in this finding/)).toHaveTextContent("sdd is named in this finding.")
  })

  it("labels an example value that the learner must replace", () => {
    render(<CommandCard resolved={withCommand({ template: "iostat -x 1 3 {device}", placeholders: ["device"] })} />)

    expect(screen.getByRole("button", { name: "Copy command: iostat -x 1 3 sda" })).toBeInTheDocument()
    expect(screen.getByText(/is an example/)).toHaveTextContent(
      "sda is an example: replace it with the block device you are investigating.",
    )
  })

  it("never inserts an unsafe value, even if one arrives", () => {
    render(<CommandCard resolved={withCommand({ template: "iostat -x 1 3 {device}", placeholders: ["device"] }, { device: "sda; reboot" })} />)

    expect(screen.getByRole("button", { name: "Copy command: iostat -x 1 3 sda" })).toBeInTheDocument()
    expect(screen.queryByText(/reboot/)).not.toBeInTheDocument()
  })

  it("shows what the command needs", () => {
    render(<CommandCard resolved={withCommand({ needs_root: true, package: "sysstat" })} />)

    expect(screen.getByText(/Needs root/)).toBeInTheDocument()
    expect(screen.getByText(/May need installing first/)).toHaveTextContent("sysstat package (Debian and Ubuntu name)")
  })

  it("explains how to read the output, with the example marked as not from this machine", () => {
    const { command } = pidstat
    render(<CommandCard resolved={pidstat} />)

    const details = screen.getByText("How to read the output").closest("details")!
    expect(within(details).getByText(/Example output, written to illustrate: not from this machine./)).toBeInTheDocument()
    for (const field of command.output_fields) expect(within(details).getByText(field.field)).toBeInTheDocument()
    expect(within(details).getByText("What to look for")).toBeInTheDocument()
    expect(within(details).getByText(command.healthy_looks_like)).toBeInTheDocument()
    expect(within(details).getByText("On other systems")).toBeInTheDocument()
    expect(within(details).getByText("WSL2:")).toBeInTheDocument()
  })

  it("renders backticks as code and never renders markup from content", () => {
    render(<CommandCard resolved={withCommand({ purpose: "Run <b>this</b> and read `r`." })} />)

    const purpose = screen.getByText(/Run <b>this<\/b> and read/)
    expect(purpose.querySelector("b")).toBeNull()
    expect(purpose.querySelector("code")).toHaveTextContent("r")
  })
})
