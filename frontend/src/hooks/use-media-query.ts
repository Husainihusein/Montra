import { useSyncExternalStore } from "react"

/** Whether a CSS media query matches now, updated as the window changes (false without matchMedia). */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      if (typeof window.matchMedia !== "function") return () => {}
      const list = window.matchMedia(query)
      list.addEventListener("change", onChange)
      return () => list.removeEventListener("change", onChange)
    },
    () => typeof window.matchMedia === "function" && window.matchMedia(query).matches,
    () => false,
  )
}
