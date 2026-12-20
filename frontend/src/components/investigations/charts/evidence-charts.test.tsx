import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { MemoryRouter, useLocation, useNavigate, useSearchParams } from "react-router"

import type { Finding, InvestigationResponse, MetricSeriesResponse, RawSeriesPoint } from "@/api/types"
import { parseChartRange, rangeSearch } from "@/lib/evidence-charts"
import { formatSeriesValue } from "@/lib/series-format"
import { mockChartSize } from "@/test/chart"
import { jsonResponse, makeInvestigation } from "@/test/fixtures"
import { bucketedSeries, metricInfo, rawSeries, stats } from "@/test/series-fixtures"

import { EvidenceCharts } from "./evidence-charts"

// The fixture investigation: montra-dev, 07:52:02.071201–08:07:02.071201 UTC, 148 samples.
const INVESTIGATION = makeInvestigation()
const finding = (ruleId: string) => INVESTIGATION.findings.find((candidate) => candidate.rule_id === ruleId)!
// disk.io_activity charts disk_write_iops and disk_iops, and cites snapshot #1315 at 07:59:00Z.
const DISK = finding("disk.io_activity")
const LOAD_TIME = Date.parse("2026-12-20T12:00:00Z")

const IOPS = [metricInfo("disk_write_iops", { unit: "IOPS", available: 3 }), metricInfo("disk_iops", { unit: "IOPS", derived: true, available: 3 })]

const point = (snapshotId: number, timestamp: string, iops: number | null): RawSeriesPoint => ({
  timestamp,
  snapshot_id: snapshotId,
  values: { disk_write_iops: iops, disk_iops: iops },
})

/** A raw response for the investigation window, as the series API returns it. */
function windowResponse(overrides: Partial<Extract<MetricSeriesResponse, { resolution: "raw" }>> = {}) {
  const points = [
    point(1314, "2026-12-19T07:58:54.012345Z", 4),
    point(1315, "2026-12-19T07:59:00.008121Z", 9.98),
    point(1316, "2026-12-19T07:59:06.004002Z", 5),
  ]
  return rawSeries(points, {
    start: INVESTIGATION.window_start,
    end: INVESTIGATION.window_end,
    expected_samples: 150,
    samples: 148,
    metrics: IOPS,
    ...overrides,
  })
}

/** The same window summarised in buckets (as for a long investigation). */
function bucketedResponse() {
  return bucketedSeries(
    [{ start: INVESTIGATION.window_start, end: INVESTIGATION.window_end, samples: 148, values: { disk_write_iops: stats(5, 1, 9.98, 148), disk_iops: stats(5, 1, 9.98, 148) } }],
    900,
    { start: INVESTIGATION.window_start, end: INVESTIGATION.window_end, samples: 148, metrics: IOPS },
  )
}

type Route = (url: URL) => Response | Promise<Response>

function mockSeries(route: Route) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://localhost")
    if (url.pathname !== "/api/v1/metrics/series") throw new Error(`Unexpected request: ${url}`)
    return route(url)
  })
  vi.stubGlobal("fetch", fetchMock)
  const urls = () => fetchMock.mock.calls.map(([input]) => new URL(String(input), "http://localhost"))
  return { fetchMock, urls }
}

/** Stands in for the investigation page: reads ?range= and builds range links, as the page will. */
function Harness({ investigation, finding }: { investigation: InvestigationResponse; finding: Finding }) {
  const [params] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  return (
    <>
      <output data-testid="location">{location.search}</output>
      <button type="button" onClick={() => void navigate(-1)}>
        Browser back
      </button>
      <EvidenceCharts
        investigation={investigation}
        finding={finding}
        range={parseChartRange(params.get("range"), finding)}
        rangeHref={(range) => rangeSearch(params, range)}
        loadTimeMs={LOAD_TIME}
      />
    </>
  )
}

function renderCharts(target: Finding = DISK, { path = "/investigations/7?finding=disk.io_activity", investigation = INVESTIGATION } = {}) {
  mockChartSize()
  // Retries happen immediately in tests; whether they happen at all is the container's choice.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, retryDelay: 0 } } })
  const ui = (current: Finding) => (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Harness investigation={investigation} finding={current} />
      </MemoryRouter>
    </QueryClientProvider>
  )
  const result = render(ui(target))
  return { ...result, client, showFinding: (next: Finding) => result.rerender(ui(next)) }
}

const chartCount = () => screen.queryAllByRole("figure").length

afterEach(() => {
  vi.unstubAllGlobals()
})

// --- Requests ---------------------------------------------------------------------------

describe("requests", () => {
  it("asks for the finding's metrics over the exact investigation window", async () => {
    const { urls } = mockSeries(() => jsonResponse(windowResponse()))
    renderCharts()

    await waitFor(() => expect(chartCount()).toBe(1))
    const [url] = urls()
    expect(url.searchParams.get("hostname")).toBe("montra-dev")
    expect(url.searchParams.getAll("metric")).toEqual(["disk_iops", "disk_write_iops"])
    expect(url.searchParams.get("start")).toBe("2026-12-19T07:52:02.071201Z")
    expect(url.searchParams.get("end")).toBe("2026-12-19T08:07:02.071201Z")
    expect(url.searchParams.get("max_points")).toBe("1000")
  })

  it("shows a placeholder while loading, then the chart", async () => {
    let respond!: (response: Response) => void
    mockSeries(() => new Promise((resolve) => (respond = resolve)))
    renderCharts()

    expect(screen.getByLabelText("Loading the measurements")).toBeInTheDocument()
    respond(jsonResponse(windowResponse()))
    await waitFor(() => expect(chartCount()).toBe(1))
    expect(screen.queryByLabelText("Loading the measurements")).toBeNull()
  })

  it("requests nothing for a finding with no chartable metrics, and says why", () => {
    const { fetchMock } = mockSeries(() => jsonResponse(windowResponse()))
    renderCharts(finding("network.errors_drops"))

    expect(fetchMock).not.toHaveBeenCalled()
    expect(screen.getByText(/Per-interface network counters can't be charted yet/)).toBeInTheDocument()
    expect(screen.queryByRole("navigation", { name: "Time range" })).toBeNull()
  })

  it("says an unknown finding recorded nothing to chart, without blaming network counters", () => {
    const { fetchMock } = mockSeries(() => jsonResponse(windowResponse()))
    renderCharts({ ...DISK, status: "unknown", evidence_refs: [] })
    expect(fetchMock).not.toHaveBeenCalled()
    expect(screen.getByText("This finding recorded no measurements to chart.")).toBeInTheDocument()
  })

  it("draws metrics in the finding's order, not the alphabetical order of the response", async () => {
    // The hook sorts metrics for its cache key, so the API lists disk_iops before disk_write_iops.
    mockSeries(() => jsonResponse(windowResponse({ metrics: [...IOPS].reverse() })))
    renderCharts()
    const legend = await screen.findByRole("group", { name: "Lines shown" })
    expect(within(legend).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Disk write operations (solid line)",
      "Disk operations (read + write) (dashed line)",
    ])
  })

  it("serves a finding seen before from the cache instead of fetching again", async () => {
    const { fetchMock } = mockSeries(() => jsonResponse(windowResponse()))
    const { showFinding } = renderCharts()
    await waitFor(() => expect(chartCount()).toBe(1))

    showFinding(finding("cpu.load"))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
    showFinding(DISK)
    await waitFor(() => expect(screen.getByText(/Disk write operations and Disk operations/)).toBeInTheDocument())
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})

// --- Errors ------------------------------------------------------------------------------

describe("errors", () => {
  it("retries a server error, then offers Retry, which loads the charts", async () => {
    let fail = true
    const { fetchMock } = mockSeries(() => (fail ? jsonResponse({ detail: "Database unavailable" }, 500) : jsonResponse(windowResponse())))
    renderCharts()

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("The measurements couldn't be loaded: Database unavailable")
    expect(fetchMock).toHaveBeenCalledTimes(3) // the first try and two retries

    fail = false
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Retry" }))
    await waitFor(() => expect(chartCount()).toBe(1))
  })

  it("does not retry a refused request, and offers no Retry", async () => {
    const { fetchMock } = mockSeries(() => jsonResponse({ detail: "The window may be at most 7 days long" }, 422))
    renderCharts()

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("The window may be at most 7 days long")
    expect(within(alert).queryByRole("button", { name: "Retry" })).toBeNull()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("says plainly when the host's stored metrics are gone", async () => {
    const { fetchMock } = mockSeries(() => jsonResponse({ detail: "No metrics for host montra-dev" }, 404))
    renderCharts()

    expect(await screen.findByRole("alert")).toHaveTextContent("Stored metrics for host montra-dev are no longer available.")
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("says the backend is unreachable when the request never gets an answer", async () => {
    mockSeries(() => Promise.reject(new TypeError("Failed to fetch")))
    renderCharts()
    expect(await screen.findByRole("alert")).toHaveTextContent("Montra can't reach its backend to load the measurements.")
  })
})

// --- Ranges -------------------------------------------------------------------------------

describe("ranges", () => {
  it("offers the window, context and the cited snapshot, with the current one marked", async () => {
    mockSeries(() => jsonResponse(windowResponse()))
    renderCharts()

    const nav = screen.getByRole("navigation", { name: "Time range" })
    const links = within(nav).getAllByRole("link")
    expect(links.map((link) => [link.textContent, link.getAttribute("href"), link.getAttribute("aria-current")])).toEqual([
      ["Investigation window", "/investigations/7?finding=disk.io_activity", "true"],
      ["With context", "/investigations/7?finding=disk.io_activity&range=context", null],
      ["Around snapshot #1315", "/investigations/7?finding=disk.io_activity&range=snapshot", null],
    ])
  })

  it("does not offer a snapshot range for a finding that cites no snapshot", () => {
    mockSeries(() => jsonResponse(windowResponse()))
    const noSnapshot = { ...DISK, evidence_refs: DISK.evidence_refs.filter((ref) => ref.kind !== "snapshot") }
    renderCharts(noSnapshot)
    expect(within(screen.getByRole("navigation", { name: "Time range" })).getAllByRole("link")).toHaveLength(2)
  })

  it("adds a window length on each side for context and shades the investigation window", async () => {
    const { urls } = mockSeries(() => jsonResponse(windowResponse()))
    renderCharts()
    await waitFor(() => expect(chartCount()).toBe(1))

    await userEvent.setup().click(screen.getByRole("link", { name: "With context" }))

    expect(screen.getByTestId("location")).toHaveTextContent("?finding=disk.io_activity&range=context")
    await waitFor(() => expect(urls()).toHaveLength(2))
    expect(urls()[1].searchParams.get("start")).toBe("2026-12-19T07:37:02.071Z")
    expect(urls()[1].searchParams.get("end")).toBe("2026-12-19T08:22:02.071Z")
    await waitFor(() => expect(document.querySelector(".evidence-window-band")?.textContent).toBe("Investigation window"))
  })

  it("never shows the previous range's chart while the new range loads", async () => {
    let respond: ((response: Response) => void) | undefined
    mockSeries((url) =>
      url.searchParams.get("start") === INVESTIGATION.window_start
        ? jsonResponse(windowResponse())
        : new Promise((resolve) => (respond = resolve)),
    )
    renderCharts()
    await waitFor(() => expect(chartCount()).toBe(1))

    await userEvent.setup().click(screen.getByRole("link", { name: "With context" }))
    await waitFor(() => expect(respond).toBeDefined())
    expect(chartCount()).toBe(0)
    expect(screen.getByLabelText("Loading the measurements")).toBeInTheDocument()

    respond!(jsonResponse(windowResponse({ start: "2026-12-19T07:37:02.071Z", end: "2026-12-19T08:22:02.071Z" })))
    await waitFor(() => expect(chartCount()).toBe(1))
  })

  it("reports when the window now holds more snapshots than the investigation used", async () => {
    mockSeries(() => jsonResponse(windowResponse({ samples: 152 })))
    renderCharts()
    expect(
      await screen.findByText("The window now holds 152 snapshots; the investigation used 148. Snapshots that arrived after it ran are included here."),
    ).toBeInTheDocument()
  })

  it("shows the empty window as such, not as zero", async () => {
    mockSeries(() => jsonResponse(windowResponse({ points: [], samples: 0, metrics: IOPS.map((metric) => ({ ...metric, available: 0 })) })))
    renderCharts()
    await waitFor(() => expect(document.querySelector(".evidence-empty")?.textContent).toBe("No snapshots in this range"))
  })
})

// --- The cited snapshot -----------------------------------------------------------------------

describe("cited snapshot", () => {
  it("marks snapshot #1315 when the investigation window comes back raw", async () => {
    mockSeries(() => jsonResponse(windowResponse()))
    renderCharts()

    await waitFor(() => expect(document.querySelector(".evidence-snapshot-marker")).not.toBeNull())
    expect(screen.getByTestId("snapshot-note")).toHaveTextContent(`Snapshot #1315 (highest value in the window): ${formatSeriesValue(9.98, "IOPS")}`)
  })

  it("never marks a different snapshot at the cited time", async () => {
    // #9999 sits exactly at the cited 07:59:00Z; #1315 itself is not in the data.
    mockSeries(() => jsonResponse(windowResponse({ points: [point(9999, "2026-12-19T07:59:00Z", 9.98)] })))
    renderCharts()

    await waitFor(() => expect(chartCount()).toBe(1))
    expect(document.querySelector(".evidence-snapshot-marker")).toBeNull()
    expect(screen.getByTestId("snapshot-note")).toHaveTextContent("isn't in the data for this range")
  })

  it("explains bucketed data, zooms in to find the snapshot by id, and Back returns from the cache", async () => {
    const { urls, fetchMock } = mockSeries((url) =>
      url.searchParams.get("start") === INVESTIGATION.window_start
        ? jsonResponse(bucketedResponse())
        : jsonResponse(windowResponse({ start: url.searchParams.get("start")!, end: url.searchParams.get("end")! })),
    )
    const user = userEvent.setup()
    renderCharts()

    const note = await screen.findByTestId("snapshot-note")
    expect(note).toHaveTextContent("This range is summarised in 15 min buckets, so snapshot #1315 (highest value in the window) can't be marked exactly.")
    expect(document.querySelector(".evidence-snapshot-marker")).toBeNull()

    await user.click(within(note).getByRole("link", { name: "Show around snapshot #1315" }))

    expect(screen.getByTestId("location")).toHaveTextContent("?finding=disk.io_activity&range=snapshot")
    await waitFor(() => expect(document.querySelector(".evidence-snapshot-marker")).not.toBeNull())
    expect(urls()[1].searchParams.get("start")).toBe("2026-12-19T07:54:00.000Z")
    expect(urls()[1].searchParams.get("end")).toBe("2026-12-19T08:04:00.000Z")
    expect(screen.getByRole("link", { name: "Around snapshot #1315" })).toHaveAttribute("aria-current", "true")

    await user.click(screen.getByRole("button", { name: "Browser back" }))
    expect(screen.getByTestId("location")).toHaveTextContent(/^\?finding=disk\.io_activity$/)
    await waitFor(() => expect(screen.getByTestId("snapshot-note")).toHaveTextContent("summarised in 15 min buckets"))
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it("offers no zoom link once already zoomed in", async () => {
    mockSeries(() => jsonResponse(bucketedResponse()))
    renderCharts(DISK, { path: "/investigations/7?finding=disk.io_activity&range=snapshot" })
    const note = await screen.findByTestId("snapshot-note")
    expect(within(note).queryByRole("link")).toBeNull()
  })

  it("shows the cited snapshot outside the window as not in the data, as for memory.pressure", async () => {
    // The fixture's memory.pressure peak (#446, 06:28:16) is outside its investigation window.
    mockSeries(() =>
      jsonResponse(
        windowResponse({
          metrics: [metricInfo("memory_usage_percent", { available: 1 }), metricInfo("swap_in_mb_s", { unit: "MB/s", available: 1 })],
          points: [{ timestamp: "2026-12-19T07:52:05Z", snapshot_id: 1200, values: { memory_usage_percent: 40, swap_in_mb_s: 0 } }],
        }),
      ),
    )
    renderCharts(finding("memory.pressure"))
    expect(await screen.findByTestId("snapshot-note")).toHaveTextContent("Snapshot #446 (highest value in the window) isn't in the data for this range")
  })
})
