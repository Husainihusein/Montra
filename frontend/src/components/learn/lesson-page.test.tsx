import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router"
import { describe, expect, it, vi } from "vitest"

import { AppRoutes } from "@/app/routes"
import { ThemeProvider } from "@/components/theme/theme-provider"
import { jsonResponse } from "@/test/fixtures"
import { REAL_LESSONS, REAL_LOAD_AVERAGE_LESSON } from "@/test/lesson-fixture"

const LESSON = REAL_LOAD_AVERAGE_LESSON
const titleOf = (key: string) => REAL_LESSONS.find((lesson) => lesson.key === key)!.title
// A second lesson for navigation; its content is load-average's, with its own key and title.
const IOWAIT = { ...LESSON, key: "iowait", title: titleOf("iowait"), related: [] }

type Handler = (url: string) => Response | Promise<Response>

function mockApi(overrides: Record<string, Handler> = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (overrides[url]) return overrides[url](url)
    if (url === "/api/v1/lessons") return jsonResponse(REAL_LESSONS)
    if (url === "/api/v1/lessons/load-average") return jsonResponse(LESSON)
    if (url === "/api/v1/lessons/iowait") return jsonResponse(IOWAIT)
    return jsonResponse({ detail: "Lesson not found." }, 404)
  })
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

/** Rendered through the app's routes at a URL, as on direct navigation or a refresh. */
function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } })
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

const section = (name: string) => screen.getByRole("region", { name })

describe("Lesson page", () => {
  it("renders the lesson from its URL", async () => {
    mockApi()

    renderAt("/learn/load-average")

    expect(await screen.findByRole("heading", { level: 1, name: "Load average" })).toBeInTheDocument()
    expect(screen.getByText("CPU · Lesson v1")).toBeInTheDocument()
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument()
    expect(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { current: "page" })).toHaveTextContent("Learn")
  })

  it("shows every prose section exactly as the lesson has it", async () => {
    mockApi()
    renderAt("/learn/load-average")
    await screen.findByRole("heading", { level: 1, name: "Load average" })

    const sections: [string, string[]][] = [
      ["The idea", LESSON.concept],
      ["Why it matters", LESSON.why_it_matters],
      ["How Montra measures it", LESSON.how_montra_measures],
    ]
    for (const [name, paragraphs] of sections) {
      // textContent drops the backticks the UI turns into code, so compare without them.
      expect(within(section(name)).getAllByRole("paragraph").map((p) => p.textContent)).toEqual(
        paragraphs.map((text) => text.replaceAll("`", "")),
      )
    }
  })

  it("renders inline code as code", async () => {
    mockApi()
    renderAt("/learn/load-average")
    await screen.findByRole("heading", { level: 1, name: "Load average" })

    const code = [...section("How Montra measures it").querySelectorAll("code")].map((element) => element.textContent)
    expect(code).toContain("/proc/loadavg")
  })

  it("explains each status the lesson covers, in status order", async () => {
    mockApi()
    renderAt("/learn/load-average")
    await screen.findByRole("heading", { level: 1, name: "Load average" })

    const results = section("What each result means")
    expect(within(results).getAllByRole("term").map((term) => term.textContent)).toEqual(["Critical", "Warning", "OK", "Unknown"])
    expect(within(results).getByText(LESSON.status_guidance.ok!)).toBeInTheDocument()
  })

  it("shows the lesson's read-only commands as copyable command cards", async () => {
    mockApi()
    renderAt("/learn/load-average")
    await screen.findByRole("heading", { level: 1, name: "Load average" })

    const commands = section("Check it yourself")
    expect(within(commands).getByText(/Montra never runs them for you/)).toBeInTheDocument()
    expect(within(commands).getAllByRole("article").map((card) => card.querySelector("pre code")?.textContent)).toEqual(
      LESSON.commands.map((command) => command.template),
    )
    expect(within(commands).getAllByRole("button", { name: /^Copy command/ })).toHaveLength(LESSON.commands.length)
    expect(within(commands).getAllByText(/not what happened during the investigation window/)).toHaveLength(LESSON.commands.length)
  })

  it("lists terms and environment notes", async () => {
    mockApi()
    renderAt("/learn/load-average")
    await screen.findByRole("heading", { level: 1, name: "Load average" })

    expect(within(section("Terms")).getAllByRole("term").map((term) => term.textContent)).toEqual(LESSON.terms.map((term) => term.term))
    const notes = within(section("On other systems")).getAllByRole("listitem")
    expect(notes).toHaveLength(LESSON.environment_notes.length)
    expect(notes[0]).toHaveTextContent(LESSON.environment_notes[0].note.replaceAll("`", ""))
  })

  it("links related lessons by title, and they open on the same page", async () => {
    mockApi()
    renderAt("/learn/load-average")
    // Titles come from the lesson list, which loads alongside the lesson.
    await screen.findByRole("link", { name: titleOf("cpu-utilisation") })

    const links = within(section("Related lessons")).getAllByRole("link")
    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual(
      LESSON.related.map((key) => [titleOf(key), `/learn/${key}`]),
    )

    await userEvent.click(within(section("Related lessons")).getByRole("link", { name: titleOf("iowait") }))
    expect(await screen.findByRole("heading", { level: 1, name: titleOf("iowait") })).toBeInTheDocument()
  })

  it("still links related lessons when the lesson list can't be loaded", async () => {
    mockApi({ "/api/v1/lessons": () => jsonResponse({ detail: "boom" }, 500) })
    renderAt("/learn/load-average")

    const related = await screen.findByRole("region", { name: "Related lessons" })
    expect(within(related).getAllByRole("link").map((link) => link.textContent)).toEqual(LESSON.related)
  })

  it("shows a placeholder while loading", () => {
    mockApi({ "/api/v1/lessons/load-average": () => new Promise<Response>(() => {}) })

    renderAt("/learn/load-average")

    return screen.findByLabelText("Loading the lesson").then((element) => expect(element).toHaveAttribute("aria-busy", "true"))
  })

  it("says when there is no such lesson", async () => {
    mockApi()

    renderAt("/learn/no-such-lesson")

    expect(await screen.findByRole("status")).toHaveTextContent("Lesson not found")
  })

  it("does not ask the backend for a key no lesson can have", async () => {
    const fetchMock = mockApi()

    renderAt("/learn/Not_A_Key")

    expect(await screen.findByRole("heading", { level: 1, name: "Lesson not found" })).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("says when the backend is unreachable, and can try again", async () => {
    let down = true
    mockApi({
      "/api/v1/lessons/load-average": () => {
        if (down) throw new TypeError("Failed to fetch")
        return jsonResponse(LESSON)
      },
    })
    renderAt("/learn/load-average")

    expect(await screen.findByRole("alert", {}, { timeout: 3000 })).toHaveTextContent("Backend unreachable")
    down = false
    await userEvent.click(screen.getByRole("button", { name: "Try again" }))
    expect(await screen.findByRole("heading", { level: 1, name: "Load average" })).toBeInTheDocument()
  })

  it("reports other errors with the backend's message", async () => {
    mockApi({ "/api/v1/lessons/load-average": () => jsonResponse({ detail: "Database exploded." }, 500) })

    renderAt("/learn/load-average")

    const alert = await screen.findByRole("alert", {}, { timeout: 3000 })
    expect(alert).toHaveTextContent("Couldn't load the lesson")
    expect(alert).toHaveTextContent("Database exploded.")
  })
})
