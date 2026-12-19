import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { Dashboard } from "@/components/dashboard/dashboard"
import { ThemeProvider } from "@/components/theme/theme-provider"
import { mockChartSize, pathCoordinates, pathPieces } from "@/test/chart"
import { jsonResponse, makeSnapshot, reportedTimeline } from "@/test/fixtures"

function renderDashboard() {
  // No retries, so error states appear immediately in tests.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <Dashboard />
      </ThemeProvider>
    </QueryClientProvider>,
  )
}

/** Answer each API path the way the backend would. */
function mockApi(routes: { latest: () => Response; history?: () => Response }) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.startsWith("/api/v1/metrics/latest")) return routes.latest()
      if (url.startsWith("/api/v1/metrics/history")) return (routes.history ?? (() => jsonResponse([])))()
      throw new Error(`Unexpected request: ${url}`)
    }),
  )
}

describe("Dashboard", () => {
  it("shows the empty state when the backend has no snapshots (404)", async () => {
    mockApi({ latest: () => jsonResponse({ detail: "No metric snapshots found." }, 404) })

    renderDashboard()

    expect(await screen.findByText("No metrics yet")).toBeInTheDocument()
    expect(screen.getByText(/python system_info\.py/)).toBeInTheDocument()
    expect(screen.getByText("Waiting for data")).toBeInTheDocument()
  })

  it("shows the unreachable state when the backend cannot be contacted", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch")
      }),
    )

    renderDashboard()

    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument()
    expect(screen.getByText("Offline")).toBeInTheDocument()
  })

  it("renders the host, headline metrics and recent samples", async () => {
    const snapshot = makeSnapshot()
    mockApi({ latest: () => jsonResponse(snapshot), history: () => jsonResponse([snapshot]) })

    renderDashboard()

    expect(await screen.findByText("Memory usage")).toBeInTheDocument()
    expect(screen.getAllByText("montra-dev").length).toBeGreaterThan(0)
    expect(screen.getByRole("meter", { name: "CPU usage" })).toHaveAttribute("aria-valuenow", "8")
    expect(screen.getByText("3.2 GB of 15.5 GB · 11.9 GB available")).toBeInTheDocument()
    expect(screen.getAllByText("1.87 MB/s").length).toBeGreaterThan(0)
    expect(screen.getAllByText("12.30 KB/s").length).toBeGreaterThan(0)
    expect(screen.getByRole("table")).toBeInTheDocument()
  })

  it("charts only the selected window when older samples come back from the API (reported bug)", async () => {
    // The real history at the time: 9 samples, a 14.5-hour pause, then 64 samples.
    const history = reportedTimeline(64)
    mockApi({ latest: () => jsonResponse(history.at(-1)), history: () => jsonResponse(history) })
    mockChartSize()

    renderDashboard()

    const cpuPanel = await screen.findByRole("region", { name: "CPU usage" })
    await waitFor(() => expect(cpuPanel.querySelector(".recharts-area-curve")).not.toBeNull())
    const curve = cpuPanel.querySelector(".recharts-area-curve")!.getAttribute("d")!

    // One continuous line across the plot, not two slivers either side of a 14-hour gap.
    expect(pathPieces(curve)).toBe(1)
    const xs = pathCoordinates(curve).map(([x]) => x)
    expect(Math.max(...xs) - Math.min(...xs)).toBeGreaterThan(450)

    // Every returned sample is still loaded; only the chart is limited to the window.
    expect(within(screen.getByRole("region", { name: "Recent samples" })).getByText("73 loaded")).toBeInTheDocument()
  })

  it("labels the network axis in KB/s when throughput is small", async () => {
    const snapshot = makeSnapshot({
      network: { ...makeSnapshot().network, download_mb_s: 0.0266, upload_mb_s: 0.0294 },
    })
    mockApi({ latest: () => jsonResponse(snapshot), history: () => jsonResponse([snapshot]) })

    renderDashboard()

    expect(await screen.findByRole("region", { name: "Network throughput (KB/s)" })).toBeInTheDocument()
  })
})
