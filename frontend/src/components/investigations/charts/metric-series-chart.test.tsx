import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import type { MetricSeriesResponse, SeriesMetricInfo } from "@/api/types"
import { locateSnapshot, snapshotTargets, type SnapshotTarget } from "@/lib/evidence-charts"
import { toChartData } from "@/lib/series-chart-data"
import { formatSeriesValue } from "@/lib/series-format"
import { mockChartSize, pathCoordinates, pathPieces } from "@/test/chart"
import { bucket, bucketedSeries, gapAt, metricInfo, rawPoint, rawSeries, stats } from "@/test/series-fixtures"

import { MetricSeriesChart, type MetricSeriesChartProps } from "./metric-series-chart"

const CPU = metricInfo("cpu_usage_percent", { unit: "%" })

/** Snapshots every 6 s with these values (null = snapshot without the metric). */
function every6s(values: (number | null)[], metric = "cpu_usage_percent", firstId = 1) {
  return values.map((value, index) => rawPoint(firstId + index, index * 6, { [metric]: value }))
}

async function renderChart(
  response: MetricSeriesResponse,
  props: Partial<MetricSeriesChartProps> & { metrics?: SeriesMetricInfo[] } = {},
) {
  mockChartSize()
  const metrics = props.metrics ?? response.metrics
  const result = render(
    <MetricSeriesChart data={toChartData(response)} metrics={metrics} unit={metrics[0].unit} {...props} />,
  )
  await waitFor(() => expect(result.container.querySelector(".recharts-cartesian-grid")).not.toBeNull())
  return result
}

const curves = (container: HTMLElement) =>
  [...container.querySelectorAll(".recharts-line-curve")].map((path) => path.getAttribute("d") ?? "")

const peakAt = (snapshotId: number, timestamp: string, metric = "cpu_usage_percent"): SnapshotTarget =>
  snapshotTargets({
    evidence_refs: [
      { kind: "snapshot", metric, snapshot_id: snapshotId, timestamp, value: 0, note: "highest value in the window", start: null, end: null, name: null, path: null },
    ],
  })[0]

// --- Raw data, gaps and missing values ----------------------------------------------

describe("raw series", () => {
  it("draws consecutive snapshots as one line, left to right", async () => {
    const { container } = await renderChart(rawSeries(every6s([10, 20, 30, 40]), { endSeconds: 24 }))

    const [line] = curves(container)
    expect(pathPieces(line)).toBe(1)
    const xs = pathCoordinates(line).map(([x]) => x)
    expect(xs).toEqual([...xs].sort((a, b) => a - b))
    expect(container.querySelector(".evidence-gap")).toBeNull()
  })

  it("breaks the line at a reporting gap, never bridging it, and shades the gap with 'No data'", async () => {
    // Snapshots 0–18 s and 300–318 s; nothing in between.
    const points = [...every6s([10, 11, 12, 13]), ...every6s([50, 51, 52, 53]).map((p, i) => rawPoint(10 + i, 300 + i * 6, p.values))]
    const response = rawSeries(points, { endSeconds: 324, gaps: [gapAt(18, 300)], gap_count: 1, total_gap_seconds: 282 })
    const { container } = await renderChart(response)

    const [line] = curves(container)
    expect(pathPieces(line)).toBe(2)

    const gaps = container.querySelectorAll(".evidence-gap")
    expect(gaps).toHaveLength(1)
    expect(within(gaps[0] as HTMLElement).getByText("No data")).toBeInTheDocument()

    // No line coordinate falls strictly inside the shaded span.
    const rect = gaps[0].querySelector("rect")!
    const left = Number(rect.getAttribute("x"))
    const right = left + Number(rect.getAttribute("width"))
    expect(pathCoordinates(line).filter(([x]) => x > left + 0.5 && x < right - 0.5)).toEqual([])
  })

  it("shades a gap at the edge of the window instead of shrinking the axis to the data", async () => {
    const response = rawSeries(every6s([10, 11, 12]), { endSeconds: 600, gaps: [gapAt(12, 600)], gap_count: 1, total_gap_seconds: 588 })
    const { container } = await renderChart(response)

    const rect = container.querySelector(".evidence-gap rect")!
    const gridLine = container.querySelector(".recharts-cartesian-grid-horizontal line")!
    // The gap runs to the right edge of the plot (where grid lines end): the axis covers the
    // whole requested window, and the data takes up only its first 2%.
    expect(Number(rect.getAttribute("x")) + Number(rect.getAttribute("width"))).toBeCloseTo(Number(gridLine.getAttribute("x2")), 0)
    const xs = pathCoordinates(curves(container)[0]).map(([x]) => x)
    expect(Math.max(...xs) - Math.min(...xs)).toBeLessThan(Number(rect.getAttribute("width")) / 20)
  })

  it("breaks the line where a snapshot didn't record the metric, without shading it as a gap", async () => {
    const { container } = await renderChart(rawSeries(every6s([10, 11, null, 13, 14]), { endSeconds: 30 }))

    expect(pathPieces(curves(container)[0])).toBe(2)
    expect(container.querySelector(".evidence-gap")).toBeNull()
    expect(container.querySelector(".evidence-isolated-point")).toBeNull()
  })

  it("draws a value with no neighbour as a dot, so it doesn't disappear", async () => {
    const { container } = await renderChart(rawSeries(every6s([10, 11, null, 42, null, 14, 15]), { endSeconds: 42 }))

    const dots = container.querySelectorAll(".evidence-isolated-point")
    expect(dots).toHaveLength(1)
    // The dot sits at the 42 value, the highest point on screen (smallest y), well above the rest.
    const ys = [...new Set(pathCoordinates(curves(container)[0]).map(([, y]) => y))].sort((a, b) => a - b)
    expect(Number(dots[0].getAttribute("cy"))).toBeCloseTo(ys[0], 1)
    expect(ys[1] - ys[0]).toBeGreaterThan(20)
  })

  it("draws a single snapshot as a dot", async () => {
    const { container } = await renderChart(rawSeries(every6s([42]), { endSeconds: 60, gaps: [gapAt(0, 60)], gap_count: 1, total_gap_seconds: 60 }))
    expect(container.querySelectorAll(".evidence-isolated-point")).toHaveLength(1)
  })

  it("says so across the plot when the range holds no snapshots", async () => {
    const response = rawSeries([], { endSeconds: 900, gaps: [gapAt(0, 900)], gap_count: 1, total_gap_seconds: 900 })
    const { container } = await renderChart(response)

    expect(container.querySelector(".evidence-empty")?.textContent).toBe("No snapshots in this range")
    expect(screen.getByText("No snapshots were stored in this range.")).toBeInTheDocument()
    expect(container.querySelectorAll(".evidence-gap")).toHaveLength(1)
  })

  it("tells snapshots without the value apart from no snapshots at all", async () => {
    const { container } = await renderChart(rawSeries(every6s([null, null]), { endSeconds: 12 }))
    expect(container.querySelector(".evidence-empty")?.textContent).toBe("No recorded values in this range")
  })
})

// --- The cited snapshot ---------------------------------------------------------------

describe("snapshot marker", () => {
  const points = every6s([10, 20, 57.248, 30], "cpu_usage_percent", 444) // ids 444..447; #446 at 12 s
  const response = rawSeries(points, { endSeconds: 24 })

  it("marks the cited snapshot, found by id, with a ring and its stored value", async () => {
    const target = peakAt(446, points[2].timestamp)
    const { container } = await renderChart(response, { snapshot: { target, location: locateSnapshot(response, target) } })

    const marker = container.querySelector(".evidence-snapshot-marker")
    expect(marker).not.toBeNull()
    // Recharts draws reference labels in their own layer, above the lines.
    const labels = [...container.querySelectorAll(".recharts-label")].map((label) => label.textContent)
    expect(labels).toContain(`#446 · ${formatSeriesValue(57.248, "%")}`)
    expect(screen.getByTestId("snapshot-note")).toHaveTextContent(
      `Snapshot #446 (highest value in the window): ${formatSeriesValue(57.248, "%")} at`,
    )
    // The ring sits on the line's highest point.
    const ring = marker!.querySelector("circle")!
    const lineYs = pathCoordinates(curves(container)[0]).map(([, y]) => y)
    expect(Number(ring.getAttribute("cy"))).toBeCloseTo(Math.min(...lineYs), 1)
  })

  it("puts the label on the inner side of a marker near the edge of the chart", async () => {
    const atEnd = rawSeries(every6s([10, 20, 30, 57], "cpu_usage_percent", 444), { endSeconds: 20 })
    const target = peakAt(447, atEnd.points[3].timestamp)
    const { container } = await renderChart(atEnd, { snapshot: { target, location: locateSnapshot(atEnd, target) } })

    const label = [...container.querySelectorAll(".recharts-label")].find((text) => text.textContent?.startsWith("#447"))!
    const ring = container.querySelector(".evidence-snapshot-marker circle")!
    expect(label.getAttribute("text-anchor")).toBe("end")
    expect(Number(label.getAttribute("x"))).toBeLessThan(Number(ring.getAttribute("cx")))
  })

  it("does not mark another snapshot that has the cited timestamp", async () => {
    // The ref says #999 at the time of #446: same time, different id, so nothing is marked.
    const target = peakAt(999, points[2].timestamp)
    const { container } = await renderChart(response, { snapshot: { target, location: locateSnapshot(response, target) } })

    expect(container.querySelector(".evidence-snapshot-marker")).toBeNull()
    expect(container.querySelector(".recharts-reference-line")).toBeNull()
    expect(screen.getByTestId("snapshot-note")).toHaveTextContent("Snapshot #999 (highest value in the window) isn't in the data for this range")
  })

  it("marks the time but no value when the snapshot didn't record the metric", async () => {
    const withNull = rawSeries(every6s([10, null, 30], "cpu_usage_percent", 445), { endSeconds: 18 })
    const target = peakAt(446, withNull.points[1].timestamp)
    const { container } = await renderChart(withNull, { snapshot: { target, location: locateSnapshot(withNull, target) } })

    expect(container.querySelector(".evidence-snapshot-marker")).toBeNull()
    expect(container.querySelector(".recharts-reference-line")).not.toBeNull()
    expect(screen.getByTestId("snapshot-note")).toHaveTextContent("is in this range but did not record CPU usage")
  })

  it("never marks a snapshot in bucketed data, and offers the action instead", async () => {
    const buckets = bucketedSeries([bucket(0, 30, 5, { cpu_usage_percent: stats(40, 20, 57.2, 5) })], 30)
    const target = peakAt(446, points[2].timestamp)
    const { container } = await renderChart(buckets, {
      snapshot: { target, location: locateSnapshot(buckets, target) },
      snapshotAction: <a href="?range=snapshot">Show around snapshot #446</a>,
    })

    expect(container.querySelector(".evidence-snapshot-marker")).toBeNull()
    expect(container.querySelector(".recharts-reference-line")).toBeNull()
    const note = screen.getByTestId("snapshot-note")
    expect(note).toHaveTextContent("This range is summarised in 30 s buckets, so snapshot #446 (highest value in the window) can't be marked exactly.")
    expect(within(note).getByRole("link", { name: "Show around snapshot #446" })).toHaveAttribute("href", "?range=snapshot")
  })

  it("shows nothing about a snapshot on a chart of other metrics", async () => {
    const target = peakAt(446, points[2].timestamp, "load_1")
    await renderChart(response, { snapshot: { target, location: locateSnapshot(response, target) } })
    expect(screen.queryByTestId("snapshot-note")).toBeNull()
  })
})

// --- Bucketed data --------------------------------------------------------------------

describe("bucketed series", () => {
  const response = bucketedSeries(
    [
      bucket(0, 30, 5, { cpu_usage_percent: stats(20, 10, 30, 5) }),
      bucket(30, 30, 4, { cpu_usage_percent: stats(25, 15, 60, 4) }),
      bucket(60, 30, 0, { cpu_usage_percent: stats(null, null, null, 0) }),
      bucket(90, 30, 5, { cpu_usage_percent: stats(22, 12, 35, 5) }),
      bucket(120, 30, 5, { cpu_usage_percent: stats(21, 11, 31, 5) }),
    ],
    30,
  )

  it("draws the average as a line and lowest–highest as a band, both broken at an empty bucket", async () => {
    const { container } = await renderChart(response)

    expect(pathPieces(curves(container)[0])).toBe(2)
    const band = container.querySelector(".evidence-band .recharts-area-area")?.getAttribute("d") ?? ""
    expect(pathPieces(band)).toBe(2)
  })

  it("draws the band around the line: its top reaches the bucket maximum, above the average", async () => {
    const { container } = await renderChart(response)
    const band = container.querySelector(".evidence-band .recharts-area-area")?.getAttribute("d") ?? ""
    const lineTop = Math.min(...pathCoordinates(curves(container)[0]).map(([, y]) => y))
    const bandTop = Math.min(...pathCoordinates(band).map(([, y]) => y))
    expect(bandTop).toBeLessThan(lineTop) // 60 (max) is drawn above 25 (highest average)
  })

  it("explains the buckets in the caption", async () => {
    await renderChart(response)
    expect(screen.getByText(/line: average per 30 s bucket; band: lowest to highest/)).toBeInTheDocument()
    expect(screen.getByText(/19 of 25 expected snapshots/)).toBeInTheDocument()
  })
})

// --- Tooltip --------------------------------------------------------------------------

describe("tooltip", () => {
  /** Move the keyboard tooltip (Recharts' accessibility layer) to the row at `index`. */
  async function tooltipAt(container: HTMLElement, index: number) {
    const user = userEvent.setup()
    const surface = container.querySelector<HTMLElement>(".recharts-surface[tabindex='0']")!
    await act(async () => surface.focus())
    // Focus starts on the first row and the arrow keys step through rows. Recharts handles one
    // key per animation frame, so wait a frame after each.
    for (const key of index === 0 ? ["{ArrowRight}", "{ArrowLeft}"] : Array<string>(index).fill("{ArrowRight}")) {
      await user.keyboard(key)
      await act(() => new Promise((resolve) => setTimeout(resolve, 40)))
    }
    // Recharts re-creates the wrapper as the tooltip appears, so look it up each time.
    const tooltip = () => container.querySelector<HTMLElement>(".recharts-tooltip-wrapper")
    await waitFor(() => expect(tooltip()?.textContent).not.toBe(""))
    // Visible, not just rendered: Recharts hides a tooltip whose values are all null by default.
    expect(tooltip()!.style.visibility).toBe("visible")
    return tooltip()!
  }

  it("shows a snapshot's id and value, and 'Not recorded' for a snapshot without the metric", async () => {
    const { container } = await renderChart(rawSeries(every6s([12.5, null], "cpu_usage_percent", 7), { endSeconds: 12 }))

    expect(await tooltipAt(container, 0)).toHaveTextContent(`Snapshot #7CPU usage${formatSeriesValue(12.5, "%")}`)
    expect(await tooltipAt(container, 1)).toHaveTextContent("Snapshot #8CPU usageNot recorded")
  })

  it("describes the gap when the cursor is inside one", async () => {
    const response = rawSeries([rawPoint(1, 0, { cpu_usage_percent: 1 }), rawPoint(2, 60, { cpu_usage_percent: 2 })], {
      endSeconds: 66, gaps: [gapAt(0, 60)], gap_count: 1, total_gap_seconds: 60,
    })
    const { container } = await renderChart(response)
    expect(await tooltipAt(container, 1)).toHaveTextContent("Reporting gap: no snapshots for 1 minCPU usageNo snapshots")
  })

  it("shows a bucket's counts, average and range, and 'No snapshots' for an empty bucket", async () => {
    const response = bucketedSeries(
      [bucket(0, 30, 4, { cpu_usage_percent: stats(20, 10, 30, 4) }), bucket(30, 30, 0, { cpu_usage_percent: stats(null, null, null, 0) })],
      30,
    )
    const { container } = await renderChart(response)
    const pct = (value: number) => formatSeriesValue(value, "%")

    expect(await tooltipAt(container, 0)).toHaveTextContent(`4 of 5 expected snapshotsCPU usage${pct(20)}${pct(10)} – ${pct(30)}`)
    expect(await tooltipAt(container, 1)).toHaveTextContent("0 of 5 expected snapshotsCPU usageNo snapshots")
  })
})

// --- Caption ---------------------------------------------------------------------------

describe("caption", () => {
  it("states the resolution, snapshot counts and gaps", async () => {
    const response = rawSeries(every6s([1, 2, 3]), {
      endSeconds: 120, expected_samples: 20, gaps: [gapAt(18, 120)], gap_count: 1, total_gap_seconds: 102,
    })
    await renderChart(response)

    const caption = screen.getByRole("figure").querySelector("figcaption")!
    expect(caption).toHaveTextContent("CPU usage (%)")
    expect(caption).toHaveTextContent("every snapshot · 3 of 20 expected snapshots · 1 reporting gap, 1 min 42 s in total")
  })

  it("says when only the longest gaps are shaded", async () => {
    const response = rawSeries(every6s([1, 2]), {
      endSeconds: 120, gaps: [gapAt(12, 120)], gap_count: 640, total_gap_seconds: 5000, gaps_truncated: true,
    })
    await renderChart(response)
    expect(screen.getByText(/640 reporting gaps, 1 h 23 min in total; the 1 longest are shaded/)).toBeInTheDocument()
  })

  it("says how many snapshots recorded a metric when some didn't", async () => {
    const metrics = [metricInfo("load_1", { unit: null, available: 2 })]
    await renderChart(rawSeries(every6s([1, null, 3], "load_1"), { endSeconds: 18, metrics }))
    expect(screen.getByText("Load average (1 min) was recorded in 2 of 3 snapshots.")).toBeInTheDocument()
  })

  it("shades the investigation window when given one", async () => {
    const response = rawSeries(every6s([1, 2, 3, 4, 5]), { endSeconds: 30 })
    const start = Date.parse(response.points[1].timestamp)
    const { container } = await renderChart(response, { windowBand: { start, end: start + 12_000, label: "Investigation window" } })
    expect(container.querySelector(".evidence-window-band")?.textContent).toBe("Investigation window")
  })
})

// --- Legend --------------------------------------------------------------------------------

describe("legend", () => {
  const IOPS = [
    metricInfo("disk_read_iops", { unit: "IOPS", available: 3 }),
    metricInfo("disk_write_iops", { unit: "IOPS", available: 3 }),
    metricInfo("disk_iops", { unit: "IOPS", derived: true, available: 3 }),
  ]
  const response = rawSeries(
    [0, 6, 12].map((s, i) => rawPoint(i + 1, s, { disk_read_iops: 1 + i, disk_write_iops: 5 + i, disk_iops: 6 + 2 * i })),
    { endSeconds: 18, metrics: IOPS },
  )

  it("names each line with its colour and dash pattern, and labels line ends", async () => {
    const { container } = await renderChart(response)

    const legend = screen.getByRole("group", { name: "Lines shown" })
    const buttons = within(legend).getAllByRole("button")
    expect(buttons.map((button) => button.textContent)).toEqual([
      "Disk read operations (solid line)",
      "Disk write operations (dashed line)",
      "Disk operations (read + write) (dotted line)",
    ])
    expect(buttons.every((button) => button.getAttribute("aria-pressed") === "true")).toBe(true)

    const dashes = [...container.querySelectorAll(".recharts-line-curve")].map((path) => path.getAttribute("stroke-dasharray"))
    expect(dashes).toEqual([null, "6 4", "1.5 3"])
    expect(container.querySelector(".evidence-end-labels")?.textContent).toBe("Disk read opera…Disk write oper…Disk operations…")
  })

  it("on a narrow screen, names lines in the legend only, leaving the plot the full width", async () => {
    const wide = window.matchMedia
    window.matchMedia = ((query: string) => ({ ...wide(query), matches: query === "(max-width: 639px)" })) as typeof window.matchMedia
    try {
      const { container } = await renderChart(response)
      expect(container.querySelector(".evidence-end-labels")).toBeNull()
      expect(within(screen.getByRole("group", { name: "Lines shown" })).getAllByRole("button")).toHaveLength(3)
    } finally {
      window.matchMedia = wide
    }
  })

  it("hides and shows a line, and keeps its colour when others are hidden", async () => {
    const user = userEvent.setup()
    const { container } = await renderChart(response)
    const write = screen.getByRole("button", { name: /Disk write operations/ })

    await user.click(write)
    expect(write).toHaveAttribute("aria-pressed", "false")
    await waitFor(() => expect(curves(container)).toHaveLength(2))
    expect([...container.querySelectorAll(".recharts-line-curve")].map((path) => path.getAttribute("stroke"))).toEqual([
      "var(--chart-1)",
      "var(--chart-3)",
    ])

    await user.click(write)
    await waitFor(() => expect(curves(container)).toHaveLength(3))
  })

  it("always keeps at least one line visible", async () => {
    const user = userEvent.setup()
    await renderChart(response)
    await user.click(screen.getByRole("button", { name: /Disk read operations/ }))
    await user.click(screen.getByRole("button", { name: /Disk write operations/ }))

    const last = screen.getByRole("button", { name: /Disk operations \(read \+ write\)/ })
    expect(last).toBeDisabled()
    expect(last).toHaveAttribute("aria-pressed", "true")
  })

  it("has no legend for a single line (the caption names it)", async () => {
    await renderChart(rawSeries(every6s([1, 2]), { endSeconds: 12, metrics: [CPU] }))
    expect(screen.queryByRole("group", { name: "Lines shown" })).toBeNull()
  })
})

// --- Data table ---------------------------------------------------------------------------

describe("data table", () => {
  it("opens on request and lists every snapshot and gap, with missing values in words", async () => {
    const user = userEvent.setup()
    const points = [rawPoint(7, 0, { cpu_usage_percent: 12.5 }), rawPoint(8, 6, { cpu_usage_percent: null }), rawPoint(9, 60, { cpu_usage_percent: 0 })]
    await renderChart(rawSeries(points, { endSeconds: 66, gaps: [gapAt(6, 60)], gap_count: 1, total_gap_seconds: 54 }))

    expect(screen.queryByRole("table")).toBeNull()
    const toggle = screen.getByRole("button", { name: "Show data table" })
    await user.click(toggle)
    expect(toggle).toHaveAttribute("aria-expanded", "true")

    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1)
    expect(rows.map((row) => within(row).getAllByRole("cell").slice(1).map((cell) => cell.textContent))).toEqual([
      ["#7", formatSeriesValue(12.5, "%")],
      ["#8", "Not recorded"], // the last snapshot before the gap
      ["Reporting gap: no snapshots for 54 s"],
      ["#9", formatSeriesValue(0, "%")],
    ])
    await user.click(screen.getByRole("button", { name: "Hide data table" }))
    expect(screen.queryByRole("table")).toBeNull()
  })

  it("lists buckets with their snapshot counts, average and range, and empty buckets as no snapshots", async () => {
    const user = userEvent.setup()
    const response = bucketedSeries(
      [
        bucket(0, 30, 4, { cpu_usage_percent: stats(20, 10, 30, 4) }),
        bucket(30, 30, 0, { cpu_usage_percent: stats(null, null, null, 0) }),
        bucket(60, 30, 5, { cpu_usage_percent: stats(null, null, null, 0) }),
      ],
      30,
    )
    await renderChart(response)
    await user.click(screen.getByRole("button", { name: "Show data table" }))

    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1)
    const pct = (value: number) => formatSeriesValue(value, "%")
    expect(rows.map((row) => within(row).getAllByRole("cell").slice(1).map((cell) => cell.textContent))).toEqual([
      ["4 of 5 expected", `${pct(20)} (${pct(10)} – ${pct(30)})`],
      ["0 of 5 expected", "No snapshots"],
      ["5 of 5 expected", "Not recorded"],
    ])
  })
})
