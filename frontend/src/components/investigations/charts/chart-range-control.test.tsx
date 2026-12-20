import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { MemoryRouter } from "react-router"

import { ChartRangeControl } from "./chart-range-control"

describe("ChartRangeControl", () => {
  it("renders each range as a link to its URL and marks the current one", () => {
    render(
      <MemoryRouter initialEntries={["/investigations/7?finding=cpu.load&range=context"]}>
        <ChartRangeControl
          options={[
            { range: "window", label: "Investigation window" },
            { range: "context", label: "With context" },
          ]}
          current="context"
          hrefFor={(range) => (range === "window" ? "?finding=cpu.load" : `?finding=cpu.load&range=${range}`)}
        />
      </MemoryRouter>,
    )

    const links = within(screen.getByRole("navigation", { name: "Time range" })).getAllByRole("link")
    expect(links.map((link) => [link.textContent, link.getAttribute("href"), link.getAttribute("aria-current")])).toEqual([
      ["Investigation window", "/investigations/7?finding=cpu.load", null],
      ["With context", "/investigations/7?finding=cpu.load&range=context", "true"],
    ])
  })
})
