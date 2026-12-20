/**
 * How each line in an evidence chart is drawn, by its position in the chart (at most three:
 * MAX_LINES_PER_CHART). Colour is the validated series palette, in its fixed order. Each slot
 * also has its own dash pattern, so lines stay distinguishable without colour: light orange and
 * aqua are below 3:1 on white, and blue and aqua are close for tritan readers in dark mode.
 */
export interface SeriesStyle {
  color: string
  /** SVG stroke-dasharray; undefined is a solid line. */
  dash: string | undefined
  /** How the pattern is described in text (legend button labels). */
  dashName: string
}

export const SERIES_STYLES: readonly SeriesStyle[] = [
  { color: "var(--chart-1)", dash: undefined, dashName: "solid line" },
  { color: "var(--chart-2)", dash: "6 4", dashName: "dashed line" },
  { color: "var(--chart-3)", dash: "1.5 3", dashName: "dotted line" },
]

export function seriesStyle(slot: number): SeriesStyle {
  return SERIES_STYLES[Math.min(slot, SERIES_STYLES.length - 1)]
}

/** Why a value is missing, worded the same in the tooltip and the data table. */
export const MISSING_TEXT = { "no-snapshots": "No snapshots", "not-recorded": "Not recorded" } as const
