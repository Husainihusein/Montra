import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useParams } from "react-router"
import { describe, expect, it, vi } from "vitest"

import type { InvestigationSummary } from "@/api/types"
import { InvestigationsPage } from "@/components/investigations/investigations-page"
import { toLocalDateTimeValue } from "@/lib/time-window"
import { jsonResponse, makeInvestigation, makeSnapshot } from "@/test/fixtures"

type Handler = (init: RequestInit) => Response | Promise<Response>

/** Answer the page's three endpoints; each can be replaced per test. */
function mockApi({
  create = () => jsonResponse(makeInvestigation({ id: 41 }), 201),
  list = () => jsonResponse([]),
  latest = () => jsonResponse(makeSnapshot()),
}: { create?: Handler; list?: Handler; latest?: Handler } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input)
    if (url.startsWith("/api/v1/metrics/latest")) return latest(init)
    if (url === "/api/v1/investigations" && init.method === "POST") return create(init)
    if (url.startsWith("/api/v1/investigations")) return list(init)
    throw new Error(`Unexpected request: ${url}`)
  })
  vi.stubGlobal("fetch", fetchMock)
  const calls = (match: (url: string, init: RequestInit) => boolean) =>
    fetchMock.mock.calls.filter(([url, init]) => match(String(url), init ?? {}))
  return {
    fetchMock,
    posts: () => calls((url, init) => url === "/api/v1/investigations" && init.method === "POST"),
    listCalls: () => calls((url, init) => url.startsWith("/api/v1/investigations") && init.method !== "POST"),
  }
}

function ResultProbe() {
  return <p>Result page for {useParams().id}</p>
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/investigations"]}>
        <Routes>
          <Route path="/investigations" element={<InvestigationsPage />} />
          <Route path="/investigations/:id" element={<ResultProbe />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const form = () => within(screen.getByRole("form", { name: "New investigation" }))
const hostField = () => form().getByRole("textbox", { name: "Host" })
const submit = () => userEvent.click(form().getByRole("button", { name: "Investigate" }))
const bodyOf = (call: unknown[]) => JSON.parse((call[1] as RequestInit).body as string)

function summary(overrides: Partial<InvestigationSummary> = {}): InvestigationSummary {
  const { evidence_summary: _evidence, findings: _findings, ...rest } = makeInvestigation()
  void _evidence
  void _findings
  return { ...rest, ...overrides }
}

describe("New investigation form", () => {
  it("pre-fills the dashboard's host and starts with all checks over the last 15 minutes", async () => {
    mockApi()
    renderPage()

    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))
    expect(form().getByRole("radio", { name: "All" })).toBeChecked()
    expect(form().getByRole("radio", { name: "15 min" })).toBeChecked()
    expect(form().getByRole("radio", { name: "Now" })).toBeChecked()
    expect(form().getByText(/changes nothing on the host/)).toBeInTheDocument()
  })

  it("sends the chosen scope and window, then opens the result", async () => {
    const api = mockApi()
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await userEvent.click(form().getByRole("radio", { name: "CPU" }))
    await userEvent.click(form().getByRole("radio", { name: "6 hours" }))
    await submit()

    expect(await screen.findByText("Result page for 41")).toBeInTheDocument()
    expect(api.posts()).toHaveLength(1)
    expect(bodyOf(api.posts()[0])).toEqual({ hostname: "montra-dev", scope: "cpu", window_minutes: 360 })
  })

  it("sends a chosen local end time as a UTC timestamp", async () => {
    const api = mockApi()
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))
    const past = new Date(Date.now() - 3 * 60 * 60_000)
    past.setSeconds(0, 0)

    await userEvent.click(form().getByRole("radio", { name: "At a time" }))
    const end = form().getByLabelText("Window ends at")
    expect(end).toHaveAccessibleDescription(/Your local time/)
    fireEvent.change(end, { target: { value: toLocalDateTimeValue(past) } })
    await submit()

    await screen.findByText("Result page for 41")
    expect(bodyOf(api.posts()[0]).window_end).toBe(past.toISOString())
  })

  it("does not send a future end time", async () => {
    const api = mockApi()
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await userEvent.click(form().getByRole("radio", { name: "At a time" }))
    const end = form().getByLabelText("Window ends at")
    fireEvent.change(end, { target: { value: toLocalDateTimeValue(new Date(Date.now() + 2 * 60 * 60_000)) } })
    await submit()

    expect(end).toHaveAttribute("aria-invalid", "true")
    expect(end).toHaveAccessibleDescription(/can't be in the future/)
    expect(api.posts()).toHaveLength(0)
  })

  it("asks for a host instead of sending an empty one", async () => {
    const api = mockApi()
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await userEvent.clear(hostField())
    await submit()

    expect(hostField()).toHaveAttribute("aria-invalid", "true")
    expect(hostField()).toHaveAccessibleDescription("Enter a host name.")
    expect(api.posts()).toHaveLength(0)
  })

  it("keeps a host the user typed even when the default host arrives later", async () => {
    let answerLatest: (response: Response) => void = () => {}
    mockApi({ latest: () => new Promise((resolve) => (answerLatest = resolve)) })
    renderPage()

    await userEvent.type(hostField(), "db-1")
    answerLatest(jsonResponse(makeSnapshot()))

    await waitFor(() => expect(hostField()).toHaveValue("db-1"))
  })

  it("shows an unknown host on the host field", async () => {
    mockApi({ create: () => jsonResponse({ detail: "No metric snapshots found for host 'typo'." }, 404) })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await submit()

    await waitFor(() => expect(hostField()).toHaveAccessibleDescription("No metric snapshots found for host 'typo'."))
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })

  it("puts validation errors on the fields the backend named, and others in an alert", async () => {
    mockApi({
      create: () =>
        jsonResponse(
          {
            detail: [
              { loc: ["body", "window_minutes"], msg: "Input should be less than or equal to 1440", input: 9999 },
              { loc: ["body", "surprise"], msg: "Extra inputs are not permitted", input: 1 },
            ],
          },
          422,
        ),
    })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await submit()

    const windowGroup = await screen.findByRole("group", { name: "Window" })
    expect(windowGroup).toHaveAccessibleDescription("Input should be less than or equal to 1440")
    expect(screen.getByRole("alert")).toHaveTextContent("Extra inputs are not permitted Nothing was stored.")
    expect(screen.getByRole("alert")).not.toHaveTextContent("9999")
  })

  it("shows a validation message without a field (window_end in the future) in an alert", async () => {
    mockApi({ create: () => jsonResponse({ detail: "window_end cannot be in the future." }, 422) })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await submit()

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The backend rejected the request. window_end cannot be in the future. Nothing was stored.",
    )
  })

  it.each<[string, () => Response | Promise<Response>, RegExp]>([
    // The backend's own 500: a failed COMMIT may still have been applied by PostgreSQL.
    [
      "the backend's 500",
      () => jsonResponse({ detail: "Could not create the investigation." }, 500),
      /The backend reported an error \("Could not create the investigation"\) that may have happened after the investigation was saved\./,
    ],
    // A plain 500 (e.g. building the response after the commit).
    [
      "a plain 500",
      () => new Response("Internal Server Error", { status: 500, statusText: "Internal Server Error" }),
      /The backend reported an error \("Internal Server Error"\)/,
    ],
    ["an unexpected status", () => jsonResponse({ detail: "Conflict" }, 409), /The backend reported an error \("Conflict"\)/],
    // The investigation was stored, but its answer could not be read.
    [
      "a success response that cannot be read",
      () => new Response("not json", { status: 201 }),
      /couldn't read the backend's answer, so it can't tell whether the investigation was stored\./,
    ],
  ])("after %s, says it may have been created and never that nothing was stored", async (_, answer, reason) => {
    const api = mockApi({ create: answer })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))
    await waitFor(() => expect(api.listCalls()).toHaveLength(1))

    await submit()

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("The investigation may have been created.")
    expect(alert).toHaveTextContent(reason)
    expect(alert).toHaveTextContent("Check the history before running it again.")
    expect(alert).not.toHaveTextContent(/nothing was stored/i)
    // Not retried, and the history is refreshed so a stored result shows up.
    expect(api.posts()).toHaveLength(1)
    await waitFor(() => expect(api.listCalls()).toHaveLength(2))
    expect(screen.queryByText(/Result page/)).not.toBeInTheDocument()
  })

  it("says nothing was stored only for answers that guarantee it (422)", async () => {
    mockApi({ create: () => jsonResponse({ detail: "window_end cannot be in the future." }, 422) })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await submit()

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("Nothing was stored.")
    expect(alert).not.toHaveTextContent("may have been created")
  })

  it("does not suggest a stored result for an unknown host (404)", async () => {
    mockApi({ create: () => jsonResponse({ detail: "No metric snapshots found for host 'typo'." }, 404) })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    await submit()

    await waitFor(() => expect(hostField()).toHaveAttribute("aria-invalid", "true"))
    expect(screen.queryByText(/may have been created/)).not.toBeInTheDocument()
  })

  it.each([
    ["a lost connection", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["a gateway error from the proxy", () => new Response("", { status: 502, statusText: "Bad Gateway" })],
  ])("after %s, says it may have been created, sends once and refreshes the history", async (_, answer) => {
    const api = mockApi({ create: answer })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))
    await waitFor(() => expect(api.listCalls()).toHaveLength(1))

    await submit()

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("The investigation may have been created.")
    expect(alert).toHaveTextContent("Check the history before running it again.")
    expect(alert).not.toHaveTextContent("Nothing was stored")
    expect(api.posts()).toHaveLength(1)
    await waitFor(() => expect(api.listCalls()).toHaveLength(2))
    expect(screen.queryByText(/Result page/)).not.toBeInTheDocument()
  })

  it("disables the button while running, so a double click sends one request", async () => {
    let answer: (response: Response) => void = () => {}
    const api = mockApi({ create: () => new Promise((resolve) => (answer = resolve)) })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))

    const button = form().getByRole("button", { name: "Investigate" })
    await userEvent.dblClick(button)
    fireEvent.submit(screen.getByRole("form", { name: "New investigation" }))

    expect(form().getByRole("button", { name: "Investigating…" })).toBeDisabled()
    expect(api.posts()).toHaveLength(1)
    answer(jsonResponse(makeInvestigation({ id: 41 }), 201))
    expect(await screen.findByText("Result page for 41")).toBeInTheDocument()
  })

  it("clears a previous error when the form is edited", async () => {
    mockApi({ create: () => jsonResponse({ detail: "window_end cannot be in the future." }, 422) })
    renderPage()
    await waitFor(() => expect(hostField()).toHaveValue("montra-dev"))
    await submit()
    await screen.findByRole("alert")

    await userEvent.click(form().getByRole("radio", { name: "Memory" }))

    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })
})

describe("Investigation history", () => {
  it("shows a loading state, then each investigation linking to its result", async () => {
    let answer: (response: Response) => void = () => {}
    mockApi({ list: () => new Promise((resolve) => (answer = resolve)) })
    renderPage()

    expect(screen.getByLabelText("Loading investigations")).toHaveAttribute("aria-busy", "true")
    answer(
      jsonResponse([
        summary({ id: 6, scope: "disk", overall_status: "unknown", status_counts: { critical: 0, warning: 0, info: 1, ok: 1, unknown: 3 } }),
        summary({ id: 4, overall_status: "info", status_counts: { critical: 0, warning: 0, info: 2, ok: 11, unknown: 0 } }),
      ]),
    )

    const rows = await screen.findAllByRole("link", { name: /#\d/ })
    expect(rows).toHaveLength(2)
    expect(rows[0]).toHaveAttribute("href", "/investigations/6")
    expect(within(rows[0]).getByText("Unknown")).toBeInTheDocument()
    expect(rows[0]).toHaveTextContent("Disk · 15 min on montra-dev")
    expect(rows[0]).toHaveAccessibleName(expect.stringContaining("1 Info, 1 OK, 3 Unknown"))
    expect(within(rows[1]).getByText("Info")).toBeInTheDocument()
    expect(rows[1]).toHaveAccessibleName(expect.stringContaining("2 Info, 11 OK"))
  })

  it("opens a result from the history", async () => {
    mockApi({ list: () => jsonResponse([summary({ id: 6 })]) })
    renderPage()

    await userEvent.click(await screen.findByRole("link", { name: /#6/ }))

    expect(screen.getByText("Result page for 6")).toBeInTheDocument()
  })

  it("shows an older investigation's stored overall status, with its unknown count visible", async () => {
    // Engine 1.1.x stored "ok" for a mix of ok and unknown; records are shown as stored.
    mockApi({
      list: () =>
        jsonResponse([
          summary({ id: 3, engine_version: "1.1.1", overall_status: "ok", status_counts: { critical: 0, warning: 0, info: 0, ok: 3, unknown: 9 } }),
        ]),
    })
    renderPage()

    const row = await screen.findByRole("link", { name: /#3/ })
    expect(within(row).getByText("OK")).toBeInTheDocument()
    expect(row).toHaveAccessibleName(expect.stringContaining("3 OK, 9 Unknown"))
    expect(row).toHaveTextContent("engine 1.1.1")
  })

  it("explains an empty history", async () => {
    mockApi()
    renderPage()

    expect(await screen.findByRole("status", { name: undefined })).toHaveTextContent("No investigations yet")
  })

  it("says when the backend is unreachable and retries on request", async () => {
    let fail = true
    const api = mockApi({
      list: () => (fail ? Promise.reject(new TypeError("Failed to fetch")) : jsonResponse([summary({ id: 6 })])),
    })
    renderPage()

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("Backend unreachable")
    fail = false
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }))

    expect(await screen.findByRole("link", { name: /#6/ })).toBeInTheDocument()
    expect(api.listCalls()).toHaveLength(2)
  })

  it("shows the backend's message for other errors", async () => {
    mockApi({ list: () => jsonResponse({ detail: "Database unavailable." }, 500) })
    renderPage()

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("Couldn't load the history")
    expect(alert).toHaveTextContent("Database unavailable.")
  })
})

describe("Investigations page", () => {
  it("explains every status in visible text", async () => {
    mockApi()
    renderPage()

    const legend = screen.getByRole("region", { name: "What the statuses mean" })
    expect(within(legend).getByText(/not a healthy result/)).toBeVisible()
  })
})

describe("History row accessible name", () => {
  it("reads as separate words for screen readers", async () => {
    mockApi({ list: () => jsonResponse([summary({ id: 6, scope: "disk" })]) })
    renderPage()

    const row = await screen.findByRole("link", { name: /#6/ })
    expect(row).toHaveAccessibleName(expect.stringContaining("Disk · 15 min on montra-dev"))
    expect(row).toHaveAccessibleName(expect.stringMatching(/ago \(.+\) · engine/))
  })
})
