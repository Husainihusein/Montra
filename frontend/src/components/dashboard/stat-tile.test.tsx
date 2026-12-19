import { render, screen } from "@testing-library/react"
import { Cpu } from "lucide-react"
import { describe, expect, it } from "vitest"

import { StatTile } from "@/components/dashboard/stat-tile"

describe("StatTile", () => {
  it("shows the label, value, detail and an accessible meter", () => {
    render(
      <StatTile label="CPU" icon={Cpu} value="42.0%" detail="8 logical cores" meterPercent={42} status="ok" />,
    )

    expect(screen.getByText("CPU")).toBeInTheDocument()
    expect(screen.getByText("42.0%")).toBeInTheDocument()
    expect(screen.getByText("8 logical cores")).toBeInTheDocument()
    expect(screen.getByRole("meter", { name: "CPU usage" })).toHaveAttribute("aria-valuenow", "42")
  })

  it("names the status in words, not only colour", () => {
    render(<StatTile label="Disk /" icon={Cpu} value="93.0%" meterPercent={93} status="critical" />)

    expect(screen.getByText("Critical")).toBeInTheDocument()
  })

  it("clamps the meter to 0–100", () => {
    render(<StatTile label="CPU" icon={Cpu} value="x" meterPercent={140} />)

    const fill = screen.getByRole("meter").firstElementChild as HTMLElement
    expect(fill.style.width).toBe("100%")
  })
})
