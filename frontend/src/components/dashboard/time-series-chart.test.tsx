import { render, waitFor } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { TimeSeriesChart, type ChartSeries } from "@/components/dashboard/time-series-chart"
import { throughputAxis } from "@/lib/format"
import { toChartPoints, type ChartPoint } from "@/lib/series"
import { mockChartSize, pathCoordinates, pathPieces } from "@/test/chart"
import { makeSnapshot, sampleRun, snapshotAt } from "@/test/fixtures"

const CPU: ChartSeries[] = [{ key: "cpu", label: "CPU", color: "var(--chart-1)" }]
const DISK: ChartSeries[] = [{ key: "disk", label: "Disk", color: "var(--chart-1)" }]
const NETWORK: ChartSeries[] = [
  { key: "download", label: "Download", color: "var(--chart-1)" },
  { key: "upload", label: "Upload", color: "var(--chart-2)" },
]

/** Render a chart at a fixed size and wait until Recharts has drawn its curves. */
async function renderChart(
  data: ChartPoint[],
  series: ChartSeries[],
  options: { yDomain?: [number, number]; formatAxis?: (value: number) => string } = {},
) {
  mockChartSize()
  const curveSelector = series.length > 1 ? ".recharts-line-curve" : ".recharts-area-curve"
  const { container } = render(
    <TimeSeriesChart data={data} series={series} formatValue={String} {...options} />,
  )
  await waitFor(() => expect(container.querySelectorAll(curveSelector)).toHaveLength(series.length))
  const curves = [...container.querySelectorAll(curveSelector)].map((path) => path.getAttribute("d") ?? "")
  return { container, curves }
}

/** Points with given values every 6 s. */
function pointsWith(key: keyof Omit<ChartPoint, "time">, values: (number | null)[]): ChartPoint[] {
  return values.map((value, index) => ({
    time: index * 6000,
    cpu: 1,
    memory: 1,
    disk: 1,
    download: 1,
    upload: 1,
    [key]: value,
  }))
}

describe("TimeSeriesChart rendering", () => {
  it("draws chronological samples as one continuous line from left to right", async () => {
    const data = toChartPoints(sampleRun(0, 40), 100)

    const { curves } = await renderChart(data, CPU, { yDomain: [0, 100] })

    expect(pathPieces(curves[0])).toBe(1)
    const xs = pathCoordinates(curves[0]).map(([x]) => x)
    expect(xs).toEqual([...xs].sort((a, b) => a - b))
  })

  it("draws a constant disk value as a horizontal line across the chart", async () => {
    // The reported case: disk steady at 0.6% on a 0–100% axis.
    const disk = { ...makeSnapshot().disk, usage_percent: 0.6 }
    const data = toChartPoints(sampleRun(0, 40).map((s) => ({ ...s, disk })), 100)

    const { curves } = await renderChart(data, DISK, { yDomain: [0, 100] })

    const coordinates = pathCoordinates(curves[0])
    expect(new Set(coordinates.map(([, y]) => y)).size).toBe(1)
    // It spans the plot width (472 px here), not a sliver at one edge.
    const xs = coordinates.map(([x]) => x)
    expect(Math.max(...xs) - Math.min(...xs)).toBeGreaterThan(450)
  })

  it("places CPU values at the right heights on a 0–100% axis", async () => {
    const { curves } = await renderChart(pointsWith("cpu", [10, 50, 90]), CPU, { yDomain: [0, 100] })

    // "M p0 C c c p1 C c c p2": the data points are coordinates 0, 3 and 6.
    const coordinates = pathCoordinates(curves[0])
    const [low, middle, high] = [coordinates[0][1], coordinates[3][1], coordinates[6][1]]
    // SVG y grows downwards: higher usage is nearer the top.
    expect(low).toBeGreaterThan(middle)
    expect(middle).toBeGreaterThan(high)
    // Even spacing: 10→50 and 50→90 are the same distance.
    expect(low - middle).toBeCloseTo(middle - high, 0)
  })

  it("draws download and upload as two separate, correctly coloured series with a legend", async () => {
    const data = toChartPoints(sampleRun(0, 10), 100)

    const { container, curves } = await renderChart(data, NETWORK)

    expect(curves).toHaveLength(2)
    const strokes = [...container.querySelectorAll(".recharts-line-curve")].map((path) => path.getAttribute("stroke"))
    expect(strokes).toEqual(["var(--color-download)", "var(--color-upload)"])
    // download (1.874 MB/s) is drawn above upload (0.0123 MB/s).
    expect(pathCoordinates(curves[0])[0][1]).toBeLessThan(pathCoordinates(curves[1])[0][1])
    const legend = container.querySelector(".recharts-legend-wrapper")!.textContent
    expect(legend).toContain("Download")
    expect(legend).toContain("Upload")
  })

  it("keeps end labels apart when download and upload end at almost the same value", async () => {
    // The reported overlap: both ≈ 2.8 MB/s at the newest sample.
    const data = pointsWith("download", [1, 2, 2.797]).map((point, index) => ({
      ...point,
      upload: [1, 2, 2.795][index],
    }))

    const { container } = await renderChart(data, NETWORK)

    const labels = [...container.querySelectorAll("text")].filter((text) =>
      ["Download", "Upload"].includes(text.textContent ?? ""),
    )
    expect(labels).toHaveLength(2)
    const [first, second] = labels.map((label) => Number(label.getAttribute("y")))
    expect(Math.abs(first - second)).toBeGreaterThanOrEqual(13)
  })

  it("breaks the download line at a null throughput sample instead of bridging it", async () => {
    const network = { ...makeSnapshot().network, elapsed_seconds: null, download_mb_s: null, upload_mb_s: null }
    const history = [...sampleRun(0, 5), snapshotAt(30, { network }), ...sampleRun(36, 5)]

    const { curves } = await renderChart(toChartPoints(history, 100), NETWORK)

    expect(pathPieces(curves[0])).toBe(2)
    expect(pathPieces(curves[1])).toBe(2)
  })

  it("shows an outage as a gap, not a straight line across the missing time", async () => {
    // Every 6 s, a 2-minute outage, then every 6 s again.
    const history = [...sampleRun(0, 10), ...sampleRun(60 + 120, 10)]

    const { curves } = await renderChart(toChartPoints(history, 100), CPU, { yDomain: [0, 100] })

    expect(pathPieces(curves[0])).toBe(2)
  })

  it("labels small throughput axes in readable KB/s numbers", async () => {
    const data = pointsWith("download", [0.01, 0.03, 0.05])
    const axis = throughputAxis(0.05)

    const { container } = await renderChart(data, NETWORK, { formatAxis: axis.formatTick })

    const ticks = [...container.querySelectorAll(".recharts-yAxis-tick-labels text")].map((t) => t.textContent)
    expect(axis.unit).toBe("KB/s")
    expect(ticks.length).toBeGreaterThan(2)
    expect(ticks).not.toContain("0.0")
    expect(ticks.filter((tick) => tick !== "0").every((tick) => Number(tick) >= 1)).toBe(true)
  })
})
