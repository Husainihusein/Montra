import { createContext, useContext } from "react"

export type Theme = "light" | "dark" | "system"
export type ResolvedTheme = "light" | "dark"

/** localStorage key. index.html reads the same key to apply the theme before React loads. */
export const THEME_STORAGE_KEY = "montra-theme"

export interface ThemeContextValue {
  /** What the user chose: light, dark, or follow the operating system. */
  theme: Theme
  /** What is actually shown right now (system resolved to light or dark). */
  resolvedTheme: ResolvedTheme
  setTheme: (theme: Theme) => void
}

export const ThemeContext = createContext<ThemeContextValue | null>(null)

export function useTheme(): ThemeContextValue {
  const context = useContext(ThemeContext)
  if (context === null) {
    throw new Error("useTheme() must be used inside <ThemeProvider>")
  }
  return context
}
