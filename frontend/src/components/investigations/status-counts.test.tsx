import { render } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { StatusCounts } from "@/components/investigations/status-counts"

describe("StatusCounts", () => {
  it("lists non-zero counts most severe first, with unknown last", () => {
    const { container } = render(<StatusCounts counts={{ critical: 1, warning: 0, info: 2, ok: 7, unknown: 3 }} />)

    expect(container).toHaveTextContent("1 Critical, 2 Info, 7 OK, 3 Unknown")
  })

  it("says so when there are no findings", () => {
    const { container } = render(<StatusCounts counts={{ critical: 0, warning: 0, info: 0, ok: 0, unknown: 0 }} />)

    expect(container).toHaveTextContent("No findings")
  })
})
