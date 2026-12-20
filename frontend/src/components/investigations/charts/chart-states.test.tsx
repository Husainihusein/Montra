import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { ChartError, ChartNotice, ChartSkeleton } from "./chart-states"

describe("chart states", () => {
  it("marks the skeleton as loading", () => {
    render(<ChartSkeleton />)
    expect(screen.getByLabelText("Loading the measurements")).toHaveAttribute("aria-busy", "true")
  })

  it("announces an error and retries on request", async () => {
    const onRetry = vi.fn()
    render(<ChartError message="The measurements could not be loaded." onRetry={onRetry} />)

    expect(screen.getByRole("alert")).toHaveTextContent("The measurements could not be loaded.")
    await userEvent.setup().click(screen.getByRole("button", { name: "Retry" }))
    expect(onRetry).toHaveBeenCalledOnce()
  })

  it("offers no Retry when retrying can't help", () => {
    render(<ChartError message="Stored metrics for host montra-dev are no longer available." />)
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull()
  })

  it("shows a plain note", () => {
    render(<ChartNotice>No metric series to chart for this finding.</ChartNotice>)
    expect(screen.getByText("No metric series to chart for this finding.")).toBeInTheDocument()
  })
})
