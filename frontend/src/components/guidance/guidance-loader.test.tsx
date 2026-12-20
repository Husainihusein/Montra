import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { fireEvent, render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it, vi } from "vitest"

import type { FindingGuidance } from "@/api/types"
import { jsonResponse } from "@/test/fixtures"
import { REAL_FALLBACK_GUIDANCE, REAL_OK_GUIDANCE, REAL_UNKNOWN_GUIDANCE } from "@/test/guidance-fixture"

import { GuidanceLoader } from "./guidance-loader"

function mockFetch(handler: (url: string) => Response | Promise<Response>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => handler(String(input)))
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

function renderLoader(investigationId: number, findingId: number) {
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } })
  const children = vi.fn((guidance: FindingGuidance) => <p>Guided: {guidance.guidance?.variant}</p>)
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <GuidanceLoader investigationId={investigationId} findingId={findingId}>
          {children}
        </GuidanceLoader>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return children
}

describe("GuidanceLoader", () => {
  it("shows a placeholder while loading, then the guidance", async () => {
    const fetchMock = mockFetch(() => jsonResponse(REAL_OK_GUIDANCE))

    const children = renderLoader(2, 16)

    expect(screen.getByLabelText("Loading the guidance")).toHaveAttribute("aria-busy", "true")
    expect(await screen.findByText("Guided: within-capacity")).toBeInTheDocument()
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/investigations/2/findings/16/guidance")
    expect(children).toHaveBeenLastCalledWith(expect.objectContaining({ finding_id: 16, status: "ok" }))
  })

  it("passes unknown findings through with their evidence-only guidance", async () => {
    mockFetch(() => jsonResponse(REAL_UNKNOWN_GUIDANCE))

    renderLoader(3, 32)

    expect(await screen.findByText("Guided: not-enough-data")).toBeInTheDocument()
  })

  it("falls back to the lesson when the finding has no guidance", async () => {
    mockFetch(() => jsonResponse(REAL_FALLBACK_GUIDANCE))

    const children = renderLoader(2, 20)

    expect(await screen.findByText("Step-by-step guidance isn't available for this finding yet.")).toBeInTheDocument()
    expect(screen.getByText(REAL_FALLBACK_GUIDANCE.lesson_guidance!)).toBeInTheDocument()
    expect(screen.getByText(/From the lesson/)).toHaveTextContent(`From the lesson “${REAL_FALLBACK_GUIDANCE.lesson!.title}”:`)
    expect(screen.getByRole("link", { name: /Read the lesson/ })).toHaveAttribute("href", "/learn/linux-memory")
    expect(children).not.toHaveBeenCalled()
  })

  it("still links the lesson when it has no text for the status", async () => {
    mockFetch(() => jsonResponse({ ...REAL_FALLBACK_GUIDANCE, lesson_guidance: null }))

    renderLoader(2, 20)

    expect(await screen.findByRole("link", { name: /Read the lesson/ })).toBeInTheDocument()
    expect(screen.queryByText(/From the lesson/)).not.toBeInTheDocument()
  })

  it("reports a finding that is not part of the investigation, without a retry", async () => {
    const fetchMock = mockFetch(() => jsonResponse({ detail: "Finding not found in this investigation." }, 404))

    renderLoader(2, 999)

    expect(await screen.findByRole("alert")).toHaveTextContent("Guidance for this finding could not be found.")
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("offers a retry after other errors", async () => {
    let fail = true
    mockFetch(() => (fail ? jsonResponse({ detail: "boom" }, 500) : jsonResponse(REAL_OK_GUIDANCE)))

    renderLoader(2, 16)

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load the guidance for this finding.")
    fail = false
    fireEvent.click(screen.getByRole("button", { name: "Retry" }))
    expect(await screen.findByText("Guided: within-capacity")).toBeInTheDocument()
  })
})
