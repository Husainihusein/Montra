import { vi } from "vitest"

/**
 * jsdom has no layout, so Recharts' ResponsiveContainer measures 0x0 and draws nothing.
 * Give only the chart's container a size (legends, labels etc. stay 0x0, so they don't
 * steal the plot area). Mocks are restored after each test by src/test/setup.ts.
 */
export function mockChartSize(width = 600, height = 240) {
  const sized = (element: Element) => element.classList.contains("recharts-responsive-container")

  vi.stubGlobal(
    "ResizeObserver",
    class {
      private readonly callback: ResizeObserverCallback
      constructor(callback: ResizeObserverCallback) {
        this.callback = callback
      }
      observe(target: Element) {
        const contentRect = sized(target) ? { width, height } : { width: 0, height: 0 }
        this.callback([{ target, contentRect } as unknown as ResizeObserverEntry], this as unknown as ResizeObserver)
      }
      unobserve() {}
      disconnect() {}
    },
  )
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    const size = sized(this) ? { width, height } : { width: 0, height: 0 }
    return { ...size, top: 0, left: 0, right: size.width, bottom: size.height, x: 0, y: 0, toJSON() {} } as DOMRect
  })
}

/** Number of separate pieces in an SVG path: each "M" starts one; a gap makes two. */
export function pathPieces(d: string): number {
  return (d.match(/M/g) ?? []).length
}

/** The [x, y] coordinates in an SVG path (move, line and curve control/end points). */
export function pathCoordinates(d: string): [number, number][] {
  const numbers = (d.match(/-?\d+(\.\d+)?(e-?\d+)?/g) ?? []).map(Number)
  const pairs: [number, number][] = []
  for (let index = 0; index + 1 < numbers.length; index += 2) pairs.push([numbers[index], numbers[index + 1]])
  return pairs
}
