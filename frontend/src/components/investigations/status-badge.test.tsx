import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import type { InvestigationStatus } from "@/api/types"
import { StatusBadge, StatusLegend } from "@/components/investigations/status-badge"
import { INVESTIGATION_STATUSES, STATUS_COPY } from "@/lib/investigation-status"

function iconOf(status: InvestigationStatus) {
  const { container } = render(<StatusBadge status={status} />)
  const icon = container.querySelector("svg")!
  return { icon, badge: container.firstElementChild as HTMLElement }
}

describe("StatusBadge", () => {
  it.each([
    ["critical", "Critical"],
    ["warning", "Warning"],
    ["info", "Info"],
    ["ok", "OK"],
    ["unknown", "Unknown"],
  ] as const)("shows %s as the text %s", (status, label) => {
    render(<StatusBadge status={status} />)

    expect(screen.getByText(label)).toBeInTheDocument()
  })

  it("gives every status its own icon shape, hidden from screen readers", () => {
    const shapes = INVESTIGATION_STATUSES.map((status) => {
      const { icon } = iconOf(status)
      expect(icon).toHaveAttribute("aria-hidden", "true")
      return icon.getAttribute("class")!.split(" ").find((name) => name.startsWith("lucide-") && name !== "lucide-icon")
    })

    expect(new Set(shapes).size).toBe(INVESTIGATION_STATUSES.length)
  })

  it("colours only the icon, using the contrast-checked badge tokens", () => {
    const expected: Record<InvestigationStatus, string> = {
      critical: "text-status-critical",
      warning: "text-status-warning-strong",
      info: "text-status-info",
      ok: "text-status-ok-strong",
      unknown: "text-status-unknown",
    }
    for (const status of INVESTIGATION_STATUSES) {
      const { icon, badge } = iconOf(status)
      expect(icon).toHaveClass(expected[status])
      expect(badge).toHaveClass("text-foreground")
    }
  })

  it("shows unknown with a question mark in neutral grey, never green", () => {
    const { icon } = iconOf("unknown")

    expect(icon.getAttribute("class")).toMatch(/lucide-circle-(help|question-mark)/)
    expect(icon.getAttribute("class")).not.toMatch(/status-ok/)
  })

  it("does not rely on hover: no title tooltip", () => {
    for (const status of INVESTIGATION_STATUSES) {
      const { container } = render(<StatusBadge status={status} />)
      expect(container.querySelector("[title]")).toBeNull()
    }
  })

  it("can show what the status means as visible text", () => {
    render(<StatusBadge status="unknown" showDescription />)

    expect(screen.getByText("Unknown")).toBeVisible()
    expect(screen.getByText(STATUS_COPY.unknown.description)).toBeVisible()
  })
})

describe("StatusLegend", () => {
  it("lists every status with its label and meaning as visible text", () => {
    const { container } = render(<StatusLegend />)

    const legend = container.querySelector("dl")!
    expect(legend).toHaveAccessibleName("What the statuses mean")
    for (const status of INVESTIGATION_STATUSES) {
      expect(within(legend).getByText(STATUS_COPY[status].label)).toBeVisible()
      expect(within(legend).getByText(STATUS_COPY[status].description)).toBeVisible()
    }
    expect(within(legend).getAllByRole("term")).toHaveLength(5)
    expect(within(legend).getAllByRole("definition")).toHaveLength(5)
  })
})
