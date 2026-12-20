import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { AppRoutes } from "@/app/routes"
import { ThemeProvider } from "@/components/theme/theme-provider"
import { mockChartSize } from "@/test/chart"
import { jsonResponse, makeInvestigation, makeSnapshot, makeThresholds } from "@/test/fixtures"
import { REAL_LESSONS, REAL_LOAD_AVERAGE_LESSON } from "@/test/lesson-fixture"

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  )
}

const nav = () => within(screen.getByRole("navigation", { name: "Main" }))
const activeLink = () => nav().getByRole("link", { current: "page" })

beforeEach(() => {
  mockChartSize()
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.startsWith("/api/v1/metrics/latest")) return jsonResponse(makeSnapshot())
      if (url.startsWith("/api/v1/metrics/history")) return jsonResponse([makeSnapshot()])
      if (url === "/api/v1/thresholds") return jsonResponse(makeThresholds())
      if (url === "/api/v1/investigations/12") return jsonResponse(makeInvestigation({ id: 12 }))
      if (url.startsWith("/api/v1/investigations")) return jsonResponse([])
      if (url === "/api/v1/lessons") return jsonResponse(REAL_LESSONS)
      if (url.startsWith("/api/v1/lessons/")) {
        const key = url.slice("/api/v1/lessons/".length)
        const title = REAL_LESSONS.find((lesson) => lesson.key === key)?.title
        return title ? jsonResponse({ ...REAL_LOAD_AVERAGE_LESSON, key, title }) : jsonResponse({ detail: "Lesson not found." }, 404)
      }
      throw new Error(`Unexpected request: ${url}`)
    }),
  )
})

describe("App routes", () => {
  it("shows the dashboard with its controls at /", async () => {
    renderAt("/")

    expect(await screen.findByRole("meter", { name: "CPU usage" })).toBeInTheDocument()
    expect(activeLink()).toHaveTextContent("Dashboard")
    const controls = screen.getByRole("group", { name: "Dashboard controls" })
    expect(within(controls).getByRole("combobox", { name: "Time range" })).toBeInTheDocument()
    expect(within(controls).getByRole("combobox", { name: "Refresh interval" })).toBeInTheDocument()
    expect(within(controls).getByRole("status")).toBeInTheDocument()
  })

  it.each([
    ["/investigations", "Investigations", "Investigations"],
    ["/investigations/12", "Investigation #12", "Investigations"],
    ["/learn", "Learn", "Learn"],
    ["/learn/load-average", "Load average", "Learn"],
  ])("renders %s inside the shell without dashboard controls", async (path, heading, active) => {
    renderAt(path)

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument()
    expect(activeLink()).toHaveTextContent(active)
    expect(screen.queryByRole("group", { name: "Dashboard controls" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Change theme" })).toBeInTheDocument()
  })

  it("does not poll metrics on pages other than the dashboard", () => {
    renderAt("/learn")

    expect(fetch).not.toHaveBeenCalled()
  })

  it("navigates between pages from the header", async () => {
    renderAt("/")

    await userEvent.click(nav().getByRole("link", { name: "Learn" }))
    expect(screen.getByRole("heading", { level: 1, name: "Learn" })).toBeInTheDocument()

    await userEvent.click(nav().getByRole("link", { name: "Investigations" }))
    expect(await screen.findByRole("heading", { level: 1, name: "Investigations" })).toBeInTheDocument()

    await userEvent.click(nav().getByRole("link", { name: "Dashboard" }))
    expect(await screen.findByRole("group", { name: "Dashboard controls" })).toBeInTheDocument()
  })

  it("opens a finding's lesson from its Learn link", async () => {
    renderAt("/investigations/12")

    const link = await screen.findByRole("link", { name: "Learn about this" })
    const key = link.getAttribute("href")!.replace("/learn/", "")
    await userEvent.click(link)

    const title = REAL_LESSONS.find((lesson) => lesson.key === key)!.title
    expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument()
    expect(activeLink()).toHaveTextContent("Learn")
  })

  it("shows a not-found page with a way back for unknown paths", async () => {
    renderAt("/no/such/page")

    expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument()
    expect(nav().queryByRole("link", { current: "page" })).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole("link", { name: "Go to the dashboard" }))
    expect(await screen.findByRole("group", { name: "Dashboard controls" })).toBeInTheDocument()
  })
})

describe("Dashboard host name", () => {
  it("is shown once, in the host summary, not repeated in the toolbar", async () => {
    renderAt("/")
    await screen.findByRole("meter", { name: "CPU usage" })

    const controls = screen.getByRole("group", { name: "Dashboard controls" })
    expect(within(controls).queryByText(makeSnapshot().system.hostname)).not.toBeInTheDocument()
    expect(screen.getAllByText(makeSnapshot().system.hostname)).toHaveLength(1)
  })
})
