import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from "react-router"
import { describe, expect, it, vi } from "vitest"

import type { Finding, InvestigationResponse } from "@/api/types"
import { InvestigationPage } from "@/components/investigations/investigation-page"
import { jsonResponse, makeFinding, makeInvestigation } from "@/test/fixtures"
import { REAL_INVESTIGATION } from "@/test/investigation-fixture"
import { seriesFixtureResponse } from "@/test/series-fixture"

type Answer = () => Response | Promise<Response>

/** Real recorded series for the fixture investigation; a 400 for anything not recorded. */
function recordedSeries(url: URL): Response {
  const response = seriesFixtureResponse(url)
  return response ? jsonResponse(response) : jsonResponse({ detail: `No recorded series for ${url.search}` }, 400)
}

function mockApi({
  get = () => jsonResponse(REAL_INVESTIGATION),
  create = () => jsonResponse(makeInvestigation({ id: 99 }), 201),
  series = recordedSeries,
}: { get?: Answer; create?: Answer; series?: (url: URL) => Response | Promise<Response> } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input)
    if (url.startsWith("/api/v1/metrics/series?")) return series(new URL(url, "http://localhost"))
    if (url === "/api/v1/investigations" && init.method === "POST") return create()
    if (/^\/api\/v1\/investigations\/\d+$/.test(url)) return get()
    if (url.startsWith("/api/v1/investigations")) return jsonResponse([])
    throw new Error(`Unexpected request: ${url}`)
  })
  vi.stubGlobal("fetch", fetchMock)
  return {
    fetchMock,
    posts: () => fetchMock.mock.calls.filter(([, init]) => init?.method === "POST"),
    seriesRequests: () =>
      fetchMock.mock.calls
        .map(([input]) => String(input))
        .filter((url) => url.startsWith("/api/v1/metrics/series?"))
        .map((url) => new URL(url, "http://localhost").searchParams),
    gets: () => fetchMock.mock.calls.filter(([url, init]) => /\/investigations\/\d+$/.test(String(url)) && init?.method !== "POST"),
  }
}

function Location() {
  const location = useLocation()
  const navigate = useNavigate()
  return (
    <>
      <output aria-label="location">{location.pathname + location.search}</output>
      <button type="button" onClick={() => void navigate(-1)}>
        Browser back
      </button>
    </>
  )
}

function OtherInvestigation() {
  return <p>Opened investigation 99</p>
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/investigations/99" element={<OtherInvestigation />} />
          <Route path="/investigations/:id" element={<InvestigationPage />} />
          <Route path="/investigations" element={<p>History page</p>} />
        </Routes>
        <Location />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const location = () => screen.getByRole("status", { name: "location" }).textContent
const findingsPanel = () => within(screen.getByRole("region", { name: "Findings" }))
const detail = () => screen.getByRole("article")
const bodyOf = (call: unknown[]) => JSON.parse((call[1] as RequestInit).body as string)

function withFindings(findings: Finding[], overrides: Partial<InvestigationResponse> = {}) {
  const evidence = REAL_INVESTIGATION.findings.find((finding) => finding.category === "evidence")!
  return makeInvestigation({ findings: [evidence, ...findings], ...overrides })
}

describe("Investigation page states", () => {
  it("shows not found for an address that is not an id, without a request", () => {
    const api = mockApi()
    renderAt("/investigations/abc")

    expect(screen.getByRole("heading", { name: "Investigation not found" })).toBeInTheDocument()
    expect(api.fetchMock).not.toHaveBeenCalled()
  })

  it("shows not found when the backend has no such investigation", async () => {
    mockApi({ get: () => jsonResponse({ detail: "Investigation not found." }, 404) })
    renderAt("/investigations/404")

    expect(await screen.findByRole("heading", { name: "Investigation not found" })).toBeInTheDocument()
  })

  it("shows a loading state first", () => {
    mockApi({ get: () => new Promise(() => {}) })
    renderAt("/investigations/2")

    expect(screen.getByLabelText("Loading investigation")).toHaveAttribute("aria-busy", "true")
  })

  it("says when the backend is unreachable and retries on request", async () => {
    let fail = true
    const api = mockApi({ get: () => (fail ? Promise.reject(new TypeError("Failed to fetch")) : jsonResponse(REAL_INVESTIGATION)) })
    renderAt("/investigations/2")

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("Backend unreachable")
    fail = false
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }))

    expect(await screen.findByRole("heading", { level: 1, name: "Investigation #2" })).toBeInTheDocument()
    expect(api.gets()).toHaveLength(2)
  })

  it("shows the backend's message for other errors", async () => {
    mockApi({ get: () => jsonResponse({ detail: "Database unavailable." }, 500) })
    renderAt("/investigations/2")

    expect(await screen.findByRole("alert")).toHaveTextContent("Database unavailable.")
  })

  it("links back to the history", async () => {
    mockApi()
    renderAt("/investigations/2")

    await userEvent.click(screen.getByRole("link", { name: "All investigations" }))
    expect(screen.getByText("History page")).toBeInTheDocument()
  })
})

describe("Investigation header", () => {
  it("shows the stored status, host, scope, local and UTC window, engine and counts", async () => {
    mockApi()
    renderAt("/investigations/2")

    const summary = await screen.findByRole("region", { name: "Investigation summary" })
    expect(within(summary).getByRole("heading", { level: 1, name: "Investigation #2" })).toBeInTheDocument()
    expect(within(summary).getByText("Unknown")).toBeInTheDocument()
    expect(summary).toHaveTextContent("montra-dev")
    expect(summary).toHaveTextContent("All · 15 min")
    expect(summary).toHaveTextContent("(local)")
    expect(summary).toHaveTextContent(/2026-12-19 \d\d:\d\d–\d\d:\d\d UTC/)
    expect(summary).toHaveTextContent("Montra engine 1.1.0")
    expect(summary).toHaveTextContent("5 OK, 1 Unknown")
    expect(summary).toHaveTextContent("Montra can't call this host healthy: 1 of 5 health findings couldn't be evaluated.")
  })

  it("shows an older engine's stored OK as stored, with its unknowns explained", async () => {
    const older = withFindings([makeFinding({ rule_id: "a", status: "ok" }), makeFinding({ rule_id: "b", status: "unknown", reasoning: [] })], {
      overall_status: "ok",
      engine_version: "1.1.1",
    })
    mockApi({ get: () => jsonResponse(older) })
    renderAt("/investigations/2")

    const summary = await screen.findByRole("region", { name: "Investigation summary" })
    expect(within(summary).getByText("OK")).toBeInTheDocument()
    expect(summary).toHaveTextContent("Stored as OK by engine 1.1.1")
    expect(summary).toHaveTextContent("Montra engine 1.1.1")
  })
})

describe("Re-running", () => {
  it("runs the same window again with the original host, scope, length and end time", async () => {
    const stored = makeInvestigation({ scope: "disk", window_start: "2026-12-19T07:56:15.623393Z", window_end: "2026-12-19T08:56:15.623393Z" })
    const api = mockApi({ get: () => jsonResponse(stored) })
    renderAt("/investigations/2")

    await userEvent.click(await screen.findByRole("button", { name: "Run again for this window" }))

    expect(await screen.findByText("Opened investigation 99")).toBeInTheDocument()
    expect(api.posts()).toHaveLength(1)
    expect(bodyOf(api.posts()[0])).toEqual({
      hostname: "montra-dev",
      scope: "disk",
      window_minutes: 60,
      window_end: "2026-12-19T08:56:15.623393Z",
    })
  })

  it("runs the same host, scope and length ending now", async () => {
    const api = mockApi()
    renderAt("/investigations/2")

    await userEvent.click(await screen.findByRole("button", { name: "Run again ending now" }))

    await screen.findByText("Opened investigation 99")
    expect(bodyOf(api.posts()[0])).toEqual({ hostname: "montra-dev", scope: "all", window_minutes: 15 })
  })

  it("says both buttons create a new investigation record", async () => {
    mockApi()
    renderAt("/investigations/2")

    expect(await screen.findByText(/Each button creates a new investigation record; this one stays as it is\./)).toBeInTheDocument()
  })

  it("disables both buttons while running, so one click sends one request", async () => {
    const api = mockApi({ create: () => new Promise(() => {}) })
    renderAt("/investigations/2")

    const same = await screen.findByRole("button", { name: "Run again for this window" })
    await userEvent.click(same)
    await userEvent.click(same)
    await userEvent.click(screen.getByRole("button", { name: "Run again ending now" }))

    expect(same).toBeDisabled()
    expect(screen.getByRole("button", { name: "Run again ending now" })).toBeDisabled()
    expect(api.posts()).toHaveLength(1)
  })

  it("after a 500, says it may have been created, does not retry and stays on this result", async () => {
    const api = mockApi({ create: () => jsonResponse({ detail: "Could not create the investigation." }, 500) })
    renderAt("/investigations/2")

    await userEvent.click(await screen.findByRole("button", { name: "Run again for this window" }))

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("The investigation may have been created.")
    expect(alert).not.toHaveTextContent(/nothing was stored/i)
    expect(api.posts()).toHaveLength(1)
    expect(location()).toBe("/investigations/2")
  })

  it("after a 422, says nothing was stored", async () => {
    mockApi({ create: () => jsonResponse({ detail: "window_end cannot be in the future." }, 422) })
    renderAt("/investigations/2")

    await userEvent.click(await screen.findByRole("button", { name: "Run again for this window" }))

    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was stored.")
  })
})

describe("Evidence quality", () => {
  it("shows coverage from the stored summary and the evidence finding", async () => {
    mockApi()
    renderAt("/investigations/2")

    const panel = await screen.findByRole("region", { name: "Evidence quality" })
    expect(panel).toHaveTextContent("148 of 150 expected (98.7%)")
    expect(within(panel).getByRole("meter", { name: "Samples received" })).toHaveAttribute("aria-valuenow", "99")
    expect(panel).toHaveTextContent("Evidence is complete.")
    expect(panel).toHaveTextContent("Expected interval6 s")
  })

  it("reads missing summary fields as not recorded, never zero", async () => {
    mockApi({ get: () => jsonResponse(makeInvestigation({ evidence_summary: {} })) })
    renderAt("/investigations/2")

    const panel = await screen.findByRole("region", { name: "Evidence quality" })
    expect(panel).toHaveTextContent("Not recorded of Not recorded expected")
    expect(within(panel).queryByRole("meter")).not.toBeInTheDocument()
    expect(within(panel).getAllByText("Not recorded").length).toBeGreaterThanOrEqual(3)
  })

  it("lists the gaps the evidence finding recorded, saying how many of the total are shown", async () => {
    const evidence = makeFinding({
      rule_id: "evidence.coverage",
      category: "evidence",
      status: "warning",
      title: "Reporting gaps",
      evidence_refs: [
        { kind: "window", metric: null, snapshot_id: null, timestamp: null, start: "2026-12-19T06:15:00Z", end: "2026-12-19T06:30:00Z", name: null, path: null, value: null, note: "investigation window" },
        { kind: "window", metric: null, snapshot_id: null, timestamp: null, start: "2026-12-19T06:20:00Z", end: "2026-12-19T06:22:00Z", name: null, path: null, value: 120, note: "no samples" },
      ],
    })
    const investigation = makeInvestigation({
      findings: [evidence, makeFinding({ rule_id: "a", status: "ok" })],
      evidence_summary: { ...REAL_INVESTIGATION.evidence_summary, gap_count: 3 },
    })
    mockApi({ get: () => jsonResponse(investigation) })
    renderAt("/investigations/2")

    const panel = await screen.findByRole("region", { name: "Evidence quality" })
    expect(panel).toHaveTextContent("The 1 longest of 3 gaps")
    expect(panel).toHaveTextContent("(120 s)")
  })
})

describe("Findings and selection", () => {
  it("groups findings, keeps Healthy collapsed and selects the unknown finding first", async () => {
    mockApi()
    renderAt("/investigations/2")

    await screen.findByRole("region", { name: "Findings" })
    expect(findingsPanel().getByRole("region", { name: "Couldn't evaluate" })).toHaveTextContent("Couldn't evaluate (1)")
    const healthy = findingsPanel().getByText(/^Healthy/).closest("details")!
    expect(healthy).not.toHaveAttribute("open")
    expect(within(detail()).getByRole("heading", { level: 2, name: "Inode usage unknown" })).toBeInTheDocument()
    expect(findingsPanel().getByRole("link", { name: /Inode usage unknown/ })).toHaveAttribute("aria-current", "true")
  })

  it("shows the evidence finding in its own panel, not among the findings", async () => {
    mockApi()
    renderAt("/investigations/2")

    await screen.findByRole("region", { name: "Findings" })
    expect(findingsPanel().queryByText(/Evidence is complete/)).not.toBeInTheDocument()
  })

  it("keeps the selected finding in the address, moves focus to it, and Back restores the previous one", async () => {
    mockApi()
    renderAt("/investigations/2")
    await screen.findByRole("region", { name: "Findings" })

    await userEvent.click(findingsPanel().getByText(/^Healthy/))
    await userEvent.click(findingsPanel().getByRole("link", { name: /No memory pressure/ }))

    expect(location()).toBe("/investigations/2?finding=memory.pressure")
    const heading = within(detail()).getByRole("heading", { level: 2, name: "No memory pressure" })
    await waitFor(() => expect(heading).toHaveFocus())

    await userEvent.click(screen.getByRole("button", { name: "Browser back" }))
    expect(within(detail()).getByRole("heading", { level: 2, name: "Inode usage unknown" })).toBeInTheDocument()
  })

  it("opens a shared link at the finding it names, with its group expanded", async () => {
    mockApi()
    renderAt("/investigations/2?finding=cpu.load")

    expect(await screen.findByRole("heading", { level: 2, name: "Load within CPU capacity" })).toBeInTheDocument()
    expect(findingsPanel().getByText(/^Healthy/).closest("details")).toHaveAttribute("open")
  })

  it("filters by category, showing each category's combined status", async () => {
    mockApi()
    renderAt("/investigations/2")
    await screen.findByRole("region", { name: "Findings" })

    const filters = findingsPanel().getByRole("group", { name: "Filter by category" })
    // Disk has an OK and an Unknown finding: combined, that is Unknown.
    const disk = within(filters).getByRole("link", { name: /Disk/ })
    expect(disk).toHaveTextContent("Disk· Unknown")
    expect(within(filters).getByRole("link", { name: /CPU/ })).toHaveTextContent("CPU· OK")

    await userEvent.click(disk)

    expect(location()).toBe("/investigations/2?category=disk")
    expect(disk).toHaveAttribute("aria-current", "true")
    const titles = findingsPanel().getAllByRole("link", { name: /Disk$/ }).map((link) => link.textContent)
    expect(titles.length).toBe(2)
    expect(findingsPanel().queryByRole("link", { name: /Load within CPU capacity/ })).not.toBeInTheDocument()
  })

  it("ignores an unknown category in the address", async () => {
    mockApi()
    renderAt("/investigations/2?category=nonsense")

    await screen.findByRole("region", { name: "Findings" })
    expect(within(findingsPanel().getByRole("group", { name: "Filter by category" })).getByRole("link", { name: "All" })).toHaveAttribute(
      "aria-current",
      "true",
    )
  })
})

describe("Measurement charts", () => {
  const charts = () => within(screen.getByRole("region", { name: "How the measurements changed" }))
  const chartsLoaded = () => screen.findByRole("region", { name: "How the measurements changed" })

  it("charts the selected finding over the investigation window, marking its cited snapshot", async () => {
    const api = mockApi()
    renderAt("/investigations/2?finding=cpu.load")

    // load_1 (no unit) and CPU usage (%) differ in unit, so they get a chart each.
    await waitFor(() => expect(charts().getAllByRole("figure")).toHaveLength(2))
    const [request] = api.seriesRequests()
    expect(request.getAll("metric")).toEqual(["cpu_usage_percent", "load_1"])
    expect([request.get("start"), request.get("end")]).toEqual(["2026-12-19T07:52:02.071201Z", "2026-12-19T08:07:02.071201Z"])
    // Both charts describe the same window.
    expect(charts().getAllByText(/^.*every snapshot · 148 of 150 expected snapshots · no reporting gaps$/)).toHaveLength(2)
    expect(charts().getByTestId("snapshot-note")).toHaveTextContent("Snapshot #1393 (highest value in the window): 2.2 at")
  })

  it("keeps the range in the address alongside the finding, and Back returns to the previous range", async () => {
    const api = mockApi()
    renderAt("/investigations/2?finding=disk.io_activity")
    await waitFor(() => expect(charts().getByTestId("snapshot-note")).toHaveTextContent("Snapshot #1315"))

    await userEvent.click(charts().getByRole("link", { name: "Around snapshot #1315" }))
    expect(location()).toBe("/investigations/2?finding=disk.io_activity&range=snapshot")
    await waitFor(() => expect(api.seriesRequests()).toHaveLength(2))
    expect([api.seriesRequests()[1].get("start"), api.seriesRequests()[1].get("end")]).toEqual(["2026-12-19T07:54:00.000Z", "2026-12-19T08:04:00.000Z"])
    await waitFor(() => expect(charts().getByText(/99 of 100 expected snapshots/)).toBeInTheDocument())
    expect(charts().getByTestId("snapshot-note")).toHaveTextContent("Snapshot #1315 (highest value in the window)")

    await userEvent.click(screen.getByRole("button", { name: "Browser back" }))
    expect(location()).toBe("/investigations/2?finding=disk.io_activity")
    await waitFor(() => expect(charts().getByText(/148 of 150 expected snapshots/)).toBeInTheDocument())
    expect(api.seriesRequests()).toHaveLength(2) // the window came from the cache
  })

  it("opens each finding on its own window: choosing a finding or category clears the range", async () => {
    mockApi()
    renderAt("/investigations/2?finding=cpu.load&range=context")
    await waitFor(() => expect(charts().getByRole("link", { name: "With context" })).toHaveAttribute("aria-current", "true"))

    await userEvent.click(findingsPanel().getByRole("link", { name: /No memory pressure/ }))
    expect(location()).toBe("/investigations/2?finding=memory.pressure")
    expect(charts().getByRole("link", { name: "Investigation window" })).toHaveAttribute("aria-current", "true")

    await userEvent.click(charts().getByRole("link", { name: "With context" }))
    expect(location()).toBe("/investigations/2?finding=memory.pressure&range=context")
    await userEvent.click(within(findingsPanel().getByRole("group", { name: "Filter by category" })).getByRole("link", { name: /CPU/ }))
    expect(location()).toBe("/investigations/2?category=cpu")
  })

  it("keeps the category and finding when the range changes", async () => {
    mockApi()
    renderAt("/investigations/2?category=cpu&finding=cpu.load")
    await userEvent.click(await screen.findByRole("link", { name: "With context" }))
    expect(location()).toBe("/investigations/2?category=cpu&finding=cpu.load&range=context")
  })

  it("reads an unknown range, or one the finding doesn't offer, as the investigation window", async () => {
    const api = mockApi()
    renderAt("/investigations/2?finding=memory.pressure&range=nonsense")
    await waitFor(() => expect(api.seriesRequests()).toHaveLength(1))
    expect(api.seriesRequests()[0].get("start")).toBe("2026-12-19T07:52:02.071201Z")
    expect(charts().getByRole("link", { name: "Investigation window" })).toHaveAttribute("aria-current", "true")
  })

  it("shows a snapshot outside the investigation window as not in the data, without marking anything", async () => {
    // The fixture's memory.pressure cites #446 at 06:28:16, before its 07:52–08:07 window.
    mockApi()
    renderAt("/investigations/2?finding=memory.pressure")
    await chartsLoaded()
    expect(await charts().findByTestId("snapshot-note")).toHaveTextContent("Snapshot #446 (highest value in the window) isn't in the data for this range")
  })

  it("requests nothing for a finding with no metric series, and says why", async () => {
    const api = mockApi()
    renderAt("/investigations/2?finding=network.errors_drops")
    await chartsLoaded()
    expect(await charts().findByText(/Per-interface network counters can't be charted yet/)).toBeInTheDocument()
    expect(api.seriesRequests()).toHaveLength(0)
  })

  it("keeps the rest of the finding readable when the series can't be loaded", async () => {
    mockApi({ series: () => jsonResponse({ detail: "No metric snapshots found for host 'montra-dev'." }, 404) })
    renderAt("/investigations/2?finding=cpu.load")
    await chartsLoaded()

    expect(await charts().findByRole("alert")).toHaveTextContent("Stored metrics for host montra-dev are no longer available.")
    expect(screen.getByRole("region", { name: "How Montra decided" })).toBeInTheDocument()
    expect(screen.getByRole("region", { name: "Where the evidence comes from" })).toBeInTheDocument()
  })
})

describe("Finding detail", () => {
  it("separates the conclusion, measurements, conditions, unavailable evidence and evidence sources", async () => {
    mockApi()
    renderAt("/investigations/2?finding=memory.pressure")

    const article = await screen.findByRole("article")
    expect(within(article).getAllByRole("region").map((section) => section.getAttribute("aria-label"))).toEqual([
      "Conclusion",
      "What Montra measured",
      "How the measurements changed",
      "How Montra decided",
      "Unavailable evidence",
      "Where the evidence comes from",
    ])
    expect(within(article).getByRole("region", { name: "Conclusion" })).toHaveTextContent("Checked and within limits.")
  })

  it("answers conditions with Yes, No or Not evaluated, never Passed or Failed", async () => {
    mockApi()
    renderAt("/investigations/2?finding=memory.pressure")

    const conditions = await screen.findByRole("region", { name: "How Montra decided" })
    expect(conditions).toHaveTextContent("Yes (condition met)")
    expect(conditions).toHaveTextContent("No (condition not met)")
    expect(conditions).toHaveTextContent("Not evaluated (data missing)")
    expect(conditions).toHaveTextContent("Swap-in at or above 0.1 MB/s in at least 25% of samples")
    expect(conditions).toHaveTextContent("No measured value; condition: at least 0.25")
    expect(conditions).toHaveTextContent("Yes means the condition was met, which is not necessarily good or bad")
    expect(conditions).not.toHaveTextContent(/passed|failed/i)
  })

  it("names the specific condition an otherwise evaluated finding could not check", async () => {
    mockApi()
    renderAt("/investigations/2?finding=memory.pressure")

    const unavailable = await screen.findByRole("region", { name: "Unavailable evidence" })
    expect(unavailable).toHaveTextContent("The conclusion above was reached without the following")
    expect(unavailable).toHaveTextContent("Conditions not evaluated")
    expect(unavailable).toHaveTextContent("Swap-in at or above 0.1 MB/s in at least 25% of samples (needs swap_in_mb_s)")
  })

  it("explains an unknown finding with the specific metric and how much data it had", async () => {
    mockApi()
    renderAt("/investigations/2?finding=disk.inodes")

    const why = await screen.findByRole("region", { name: "Why this couldn't be evaluated" })
    expect(why).toHaveTextContent("Montra could not evaluate this, so the result is Unknown.")
    expect(why).toHaveTextContent("This is not a healthy result")
    expect(why).toHaveTextContent("Inode usage (disk_inodes_usage_percent): 0 values received, 75 needed.")
    expect(why).toHaveTextContent("Requirement: At least 10 values covering at least 50% of the 150 expected samples")
    expect(within(why).getByRole("link", { name: "How Montra decides it has enough data" })).toHaveAttribute("href", "/learn/evidence-coverage")
  })

  it("does not invent a cause when an unknown finding recorded none", async () => {
    const crashed = makeFinding({
      rule_id: "cpu.broken",
      status: "unknown",
      title: "Check could not be completed",
      summary: "Montra hit an internal error while evaluating this check, so its result is unknown. The error has been logged.",
      observations: [],
      reasoning: [],
    })
    mockApi({ get: () => jsonResponse(withFindings([crashed], { overall_status: "unknown" })) })
    renderAt("/investigations/2")

    const why = await screen.findByRole("region", { name: "Why this couldn't be evaluated" })
    expect(why).toHaveTextContent("No specific missing metric or condition was recorded for this finding; its summary above gives the reason.")
    expect(why).not.toHaveTextContent("Not enough data")
    expect(within(detail()).getByRole("region", { name: "What Montra measured" })).toHaveTextContent("This finding reported no measurements.")
  })

  it("shows a missing measurement as not available", async () => {
    const withGap = makeFinding({
      rule_id: "a",
      status: "ok",
      observations: [{ key: "gap.max", metric: null, label: "Largest gap", value: null, unit: "s", aggregation: "max" }],
    })
    mockApi({ get: () => jsonResponse(withFindings([withGap], { overall_status: "ok" })) })
    renderAt("/investigations/2")

    const measured = await screen.findByRole("region", { name: "What Montra measured" })
    expect(within(measured).getByRole("row", { name: /Largest gap/ })).toHaveTextContent("Not available")
    expect(screen.getByRole("region", { name: "Unavailable evidence" })).toHaveTextContent("Measurements not available")
  })

  it("states that correlation is not causation wherever a finding uses it", async () => {
    const correlation = makeFinding({
      rule_id: "disk.iowait_correlation",
      category: "disk",
      status: "info",
      title: "iowait follows disk activity",
      observations: [
        { key: "correlation.coefficient", metric: "disk_iops", label: "Correlation of iowait with disk IOPS", value: 0.72, unit: null, aggregation: "correlation" },
      ],
    })
    mockApi({ get: () => jsonResponse(withFindings([correlation, makeFinding({ rule_id: "cpu.load", status: "ok" })], { overall_status: "info" })) })
    renderAt("/investigations/2")

    const measured = await screen.findByRole("region", { name: "What Montra measured" })
    expect(measured).toHaveTextContent("It does not show that one caused the other.")

    await userEvent.click(findingsPanel().getByText(/^Healthy/))
    await userEvent.click(findingsPanel().getByRole("link", { name: /CPU$/ }))
    expect(screen.getByRole("region", { name: "What Montra measured" })).not.toHaveTextContent("caused")
  })

  it("lists evidence sources from the references and links to the lesson", async () => {
    mockApi()
    renderAt("/investigations/2?finding=memory.pressure")

    const sources = await screen.findByRole("region", { name: "Where the evidence comes from" })
    expect(sources).toHaveTextContent(/Samples: Swap-in rate \(swap_in_mb_s\), .+ \(0 samples\)/)
    expect(sources).toHaveTextContent(/Snapshot: #\d+, at .+, Memory usage \(memory_usage_percent\) = [\d.]+ \(highest value in the window\)/)
    expect(within(detail()).getByRole("link", { name: "Learn about this" })).toHaveAttribute("href", "/learn/linux-memory")
  })

  it("shows the device a disk finding is about", async () => {
    mockApi()
    renderAt("/investigations/2?finding=disk.inodes")

    const subjects = await screen.findByRole("list", { name: "Applies to" })
    expect(subjects).toHaveTextContent("mounted at /")
  })
})
