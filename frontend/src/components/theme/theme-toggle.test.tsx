import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { THEME_STORAGE_KEY } from "@/components/theme/theme-context"
import { ThemeProvider } from "@/components/theme/theme-provider"
import { ThemeToggle } from "@/components/theme/theme-toggle"

function renderToggle() {
  return render(
    <ThemeProvider>
      <ThemeToggle />
    </ThemeProvider>,
  )
}

async function chooseTheme(name: "Light" | "Dark" | "System") {
  const user = userEvent.setup()
  await user.click(screen.getByRole("button", { name: "Change theme" }))
  await user.click(await screen.findByRole("menuitemradio", { name }))
}

describe("ThemeToggle", () => {
  it("follows the system (light in tests) when nothing is saved", () => {
    renderToggle()

    expect(document.documentElement).not.toHaveClass("dark")
  })

  it("switches to dark, sets the class on <html> and saves the choice", async () => {
    renderToggle()

    await chooseTheme("Dark")

    expect(document.documentElement).toHaveClass("dark")
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark")
  })

  it("switches back to light", async () => {
    localStorage.setItem(THEME_STORAGE_KEY, "dark")
    renderToggle()
    expect(document.documentElement).toHaveClass("dark")

    await chooseTheme("Light")

    expect(document.documentElement).not.toHaveClass("dark")
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("light")
  })

  it("restores a saved theme on load", () => {
    localStorage.setItem(THEME_STORAGE_KEY, "dark")

    renderToggle()

    expect(document.documentElement).toHaveClass("dark")
  })
})
