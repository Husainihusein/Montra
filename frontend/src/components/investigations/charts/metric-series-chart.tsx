import { useId, useMemo, useState, type ReactNode } from "react"
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  Tooltip,
  XAxis,
  YAxis,
  usePlotArea,
  useXAxisScale,
  useYAxisScale,
} from "recharts"
import type { DotItemDotProps, TooltipContentProps } from "recharts"

import type { SeriesMetricInfo } from "@/api/types"
import { ChartContainer, type ChartConfig } from "@/components/ui/chart"
import { useMediaQuery } from "@/hooks/use-media-query"
import type { SnapshotLocation, SnapshotTarget } from "@/lib/evidence-charts"
import { formatClockTime, formatDateTime } from "@/lib/format"
import { metricLabel } from "@/lib/metric-catalog"
import { spreadLabels } from "@/lib/series"
import {
  isolatedRows,
  largestValue,
  missingReason,
  rowRange,
  rowValue,
  type ChartRow,
  type GapSpan,
  type SeriesChartData,
} from "@/lib/series-chart-data"
import { formatDuration, formatSeriesValue, seriesAxis, timeTickFormatter } from "@/lib/series-format"
import { formatWindow } from "@/lib/time-window"

import { SeriesDataTable } from "./series-data-table"
import { MISSING_TEXT, seriesStyle } from "./series-style"

/** A snapshot the finding cites, and where it is in this chart's data (matched by snapshot_id). */
export interface ChartSnapshot {
  target: SnapshotTarget
  location: SnapshotLocation
}

export interface MetricSeriesChartProps {
  data: SeriesChartData
  /** Metrics of one unit, at most three (chartGroups), in a fixed order: the order sets colours. */
  metrics: SeriesMetricInfo[]
  unit: string | null
  /** Marked on the chart only when found by id in raw data. */
  snapshot?: ChartSnapshot
  /** Offered when the snapshot can't be marked because the data is bucketed, e.g. a zoom link. */
  snapshotAction?: ReactNode
  /** A span to shade, e.g. the investigation window inside a wider range. */
  windowBand?: { start: number; end: number; label: string }
  /** Charts with the same syncId move their tooltips together. */
  syncId?: string
}

/** One row as Recharts reads it: a value per metric, and for buckets a [lowest, highest] band. */
type PlotRow = { time: number; index: number } & Record<string, number | [number, number] | null>

const bandKey = (metric: string) => `${metric}__band`

/**
 * One chart of a finding's measurements over time, for metrics sharing a unit.
 *
 * Nothing is invented: a missing value breaks the line, reporting gaps are shaded and labelled,
 * a value with no neighbour is drawn as a dot, and buckets show their average as a line with the
 * lowest-to-highest range as a band. A cited snapshot is marked only when it is in the data by
 * id. Lines differ by colour, dash pattern and name, and every number is also in the caption,
 * tooltip or data table.
 */
export function MetricSeriesChart({ data, metrics, unit, snapshot, snapshotAction, windowBand, syncId }: MetricSeriesChartProps) {
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set())
  const patternId = `gap-hatch-${useId().replace(/:/g, "")}`

  const names = metrics.map((metric) => metric.name)
  const visible = names.filter((name) => !hidden.has(name))
  const bucketed = data.resolution === "bucketed"

  // Recomputed only when the data or the metric list changes, not when lines are toggled.
  const plotRows = useMemo(
    () =>
      data.rows.map((row, index) => {
        const plot: PlotRow = { time: row.time, index }
        for (const { name } of metrics) {
          plot[name] = rowValue(row, name)
          if (data.resolution === "bucketed") plot[bandKey(name)] = rowRange(row, name)
        }
        return plot
      }),
    [data, metrics],
  )
  const isolated = useMemo(
    () => Object.fromEntries(metrics.map(({ name }) => [name, isolatedRows(data.rows, name)])),
    [data, metrics],
  )

  const axis = seriesAxis(unit, largestValue(data.rows, visible))
  const formatTime = timeTickFormatter(data.domain[1] - data.domain[0])
  const hasValues = data.rows.some((row) => visible.some((name) => rowValue(row, name) !== null))
  const multi = metrics.length > 1
  // Below Tailwind's sm breakpoint the legend alone names the lines: end labels would need a
  // wide right margin and squeeze the plot to half the screen.
  const narrow = useMediaQuery("(max-width: 639px)")
  const endLabels = multi && !narrow
  const config = Object.fromEntries(
    metrics.map((metric, slot) => [metric.name, { label: metricLabel(metric.name), color: seriesStyle(slot).color }]),
  ) satisfies ChartConfig

  const marked = snapshot && names.includes(snapshot.target.metric) && !hidden.has(snapshot.target.metric) ? snapshot : undefined
  const markedTime = marked?.location.status === "found" ? Date.parse(marked.location.point.timestamp) : undefined
  // Near either edge the label goes on the inner side of the ring, so it isn't cut off.
  const markedAt = markedTime === undefined ? 0.5 : (markedTime - data.domain[0]) / (data.domain[1] - data.domain[0])
  const labelPosition = markedAt > MARKER_EDGE ? "left" : markedAt < 1 - MARKER_EDGE ? "right" : "top"

  function toggle(name: string) {
    setHidden((current) => {
      const next = new Set(current)
      if (next.has(name)) next.delete(name)
      else if (visible.length > 1) next.add(name)
      return next
    })
  }

  return (
    <figure className="flex min-w-0 flex-col gap-2">
      <figcaption className="flex flex-col gap-1">
        <span className="text-sm font-medium">
          {listNames(names.map(metricLabel))}
          {unit && <span className="font-normal text-muted-foreground"> ({unit})</span>}
        </span>
        <ChartSummary data={data} metrics={metrics} />
        {snapshot && names.includes(snapshot.target.metric) && (
          <SnapshotNote snapshot={snapshot} unit={unit} bucketSeconds={data.bucketSeconds} action={snapshotAction} />
        )}
      </figcaption>

      {multi && (
        <div role="group" aria-label="Lines shown" className="flex flex-wrap gap-1.5">
          {metrics.map((metric, slot) => {
            const shown = !hidden.has(metric.name)
            const style = seriesStyle(slot)
            return (
              <button
                key={metric.name}
                type="button"
                aria-pressed={shown}
                disabled={shown && visible.length === 1}
                title={shown && visible.length === 1 ? "At least one line stays visible" : undefined}
                onClick={() => toggle(metric.name)}
                className="inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs text-foreground transition-colors hover:bg-accent disabled:cursor-not-allowed aria-[pressed=false]:text-muted-foreground aria-[pressed=false]:line-through"
              >
                <svg aria-hidden width="18" height="6" className={shown ? undefined : "opacity-30"}>
                  <line x1="1" y1="3" x2="17" y2="3" stroke={style.color} strokeWidth="2" strokeDasharray={style.dash} />
                </svg>
                {metricLabel(metric.name)}
                <span className="sr-only"> ({style.dashName})</span>
              </button>
            )
          })}
        </div>
      )}

      <ChartContainer config={config} className="aspect-auto h-48 w-full lg:h-60">
        <ComposedChart
          data={plotRows}
          syncId={syncId}
          margin={{ top: 16, right: endLabels ? 112 : 16, bottom: 0, left: 0 }}
        >
          <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
          <XAxis
            dataKey="time"
            type="number"
            scale="time"
            domain={data.domain}
            allowDataOverflow
            tickFormatter={formatTime}
            tickLine={false}
            axisLine={false}
            minTickGap={56}
            tickMargin={8}
          />
          <YAxis
            domain={axis.domain}
            tickFormatter={axis.formatTick}
            tickLine={false}
            axisLine={false}
            width={56}
            tickMargin={4}
            tickCount={5}
          />
          <GapLayer gaps={data.gaps} patternId={patternId} />
          {windowBand && <WindowBand {...windowBand} />}
          <Tooltip
            cursor={{ stroke: "var(--muted-foreground)", strokeWidth: 1 }}
            isAnimationActive={false}
            // Recharts drops null values and hides a tooltip left with none: that would hide it
            // exactly in gaps and empty buckets, where it explains what is missing.
            filterNull={false}
            content={(props) => <SeriesTooltip {...props} data={data} metrics={metrics} hidden={hidden} />}
          />

          {bucketed &&
            metrics.map((metric, slot) => (
              <Area
                key={bandKey(metric.name)}
                dataKey={bandKey(metric.name)}
                className="evidence-band"
                type="linear"
                hide={hidden.has(metric.name)}
                stroke="none"
                fill={seriesStyle(slot).color}
                fillOpacity={0.16}
                connectNulls={false}
                dot={false}
                activeDot={false}
                legendType="none"
                tooltipType="none"
                isAnimationActive={false}
              />
            ))}
          {metrics.map((metric, slot) => {
            const style = seriesStyle(slot)
            const dots = isolated[metric.name]
            return (
              <Line
                key={metric.name}
                dataKey={metric.name}
                name={metricLabel(metric.name)}
                type="linear"
                hide={hidden.has(metric.name)}
                stroke={style.color}
                strokeWidth={2}
                strokeDasharray={style.dash}
                connectNulls={false}
                dot={(props: DotItemDotProps) =>
                  dots.has(props.index) && props.cx != null && props.cy != null ? (
                    <circle
                      key={props.index}
                      className="evidence-isolated-point"
                      cx={props.cx}
                      cy={props.cy}
                      r={4}
                      fill={style.color}
                      stroke="var(--panel)"
                      strokeWidth={2}
                    />
                  ) : null
                }
                activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--panel)" }}
                isAnimationActive={false}
              />
            )
          })}

          {marked && markedTime !== undefined && (
            <ReferenceLine x={markedTime} stroke="var(--foreground)" strokeOpacity={0.45} strokeDasharray="2 3" />
          )}
          {marked?.location.status === "found" && marked.location.value !== null && markedTime !== undefined && (
            <ReferenceDot
              className="evidence-snapshot-marker"
              x={markedTime}
              y={marked.location.value}
              r={6}
              fill="var(--panel)"
              stroke="var(--foreground)"
              strokeWidth={2}
              label={{
                value: `#${marked.target.snapshotId} · ${formatSeriesValue(marked.location.value, unit)}`,
                position: labelPosition,
                offset: 10,
                fontSize: 11,
                fill: "var(--foreground)",
              }}
            />
          )}
          {endLabels && <EndLabels rows={plotRows} names={visible} />}
          {!hasValues && <EmptyOverlay text={data.samples === 0 ? "No snapshots in this range" : "No recorded values in this range"} />}
        </ComposedChart>
      </ChartContainer>

      <SeriesDataTable data={data} metrics={metrics} />
    </figure>
  )
}

/** Share of the x axis beyond which a marker's label moves to the inner side. */
const MARKER_EDGE = 0.85

function listNames(names: string[]): string {
  if (names.length <= 1) return names.join("")
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`
}

const iso = (ms: number) => new Date(ms).toISOString()
const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`

/** The caption's facts: range, resolution, snapshot and gap counts, and per-metric coverage. */
function ChartSummary({ data, metrics }: { data: SeriesChartData; metrics: SeriesMetricInfo[] }) {
  const resolution =
    data.resolution === "raw"
      ? "every snapshot"
      : `line: average per ${formatDuration(data.bucketSeconds ?? 0)} bucket; band: lowest to highest`
  const gaps =
    data.gapCount === 0
      ? "no reporting gaps"
      : `${plural(data.gapCount, "reporting gap")}, ${formatDuration(data.totalGapSeconds)} in total` +
        (data.gapsTruncated ? `; the ${data.gaps.length} longest are shaded` : "")
  const partial = metrics.filter((metric) => data.samples > 0 && metric.available < data.samples)

  return (
    <span className="flex flex-col gap-0.5 text-xs text-muted-foreground">
      <span>
        {[
          formatWindow(iso(data.domain[0]), iso(data.domain[1])),
          resolution,
          `${data.samples} of ${data.expectedSamples} expected snapshots`,
          gaps,
        ].join(" · ")}
      </span>
      {data.samples === 0 && <span>No snapshots were stored in this range.</span>}
      {partial.map((metric) => (
        <span key={metric.name}>
          {metricLabel(metric.name)} was recorded in {metric.available} of {data.samples} snapshots.
        </span>
      ))}
    </span>
  )
}

/** What happened to the cited snapshot, in words; the marker on the chart only repeats it. */
function SnapshotNote({
  snapshot: { target, location },
  unit,
  bucketSeconds,
  action,
}: {
  snapshot: ChartSnapshot
  unit: string | null
  bucketSeconds: number | null
  action?: ReactNode
}) {
  const name = `Snapshot #${target.snapshotId}${target.note ? ` (${target.note})` : ""}`
  let text: string
  switch (location.status) {
    case "found":
      text =
        location.value === null
          ? `${name} is in this range but did not record ${metricLabel(target.metric)}.`
          : `${name}: ${formatSeriesValue(location.value, unit)} at ${formatDateTime(Date.parse(location.point.timestamp))}, marked on the chart.`
      break
    case "missing":
      text = `${name} isn't in the data for this range, so it isn't marked.`
      break
    case "bucketed":
      text = `This range is summarised in ${formatDuration(bucketSeconds ?? 0)} buckets, so ${name.charAt(0).toLowerCase()}${name.slice(1)} can't be marked exactly.`
      break
  }
  return (
    <span className="text-xs text-muted-foreground" data-testid="snapshot-note">
      {text}
      {location.status === "bucketed" && action && <> {action}</>}
    </span>
  )
}

function clampToPlot(x: number, plot: { x: number; width: number }): number {
  return Math.min(Math.max(x, plot.x), plot.x + plot.width)
}

/** Minimum gap width, in px, for its "No data" label to fit. */
const GAP_LABEL_MIN_WIDTH = 44

/**
 * Reporting gaps as hatched spans labelled "No data" (when wide enough), drawn with the chart's
 * own scale. Hatching, not colour, marks them, and it differs from the window band's flat tint.
 */
function GapLayer({ gaps, patternId }: { gaps: GapSpan[]; patternId: string }) {
  const xScale = useXAxisScale()
  const plot = usePlotArea()
  if (!xScale || !plot) return null

  return (
    <g aria-hidden className="evidence-gaps">
      <defs>
        <pattern id={patternId} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <line x1="0" y1="0" x2="0" y2="6" stroke="var(--muted-foreground)" strokeOpacity="0.35" strokeWidth="1.5" />
        </pattern>
      </defs>
      {gaps.map((gap, index) => {
        const start = xScale(gap.start)
        const end = xScale(gap.end)
        if (start === undefined || end === undefined) return null
        const left = clampToPlot(start, plot)
        const width = clampToPlot(end, plot) - left
        if (width <= 0) return null
        return (
          <g key={index} className="evidence-gap">
            <rect x={left} y={plot.y} width={width} height={plot.height} fill="var(--muted)" fillOpacity={0.6} />
            <rect x={left} y={plot.y} width={width} height={plot.height} fill={`url(#${patternId})`} />
            {width >= GAP_LABEL_MIN_WIDTH && (
              <text x={left + width / 2} y={plot.y + 12} textAnchor="middle" fontSize={11} fill="var(--muted-foreground)">
                No data
              </text>
            )}
          </g>
        )
      })}
    </g>
  )
}

/** A lightly tinted span with dashed edges and a label, e.g. the investigation window. */
function WindowBand({ start, end, label }: { start: number; end: number; label: string }) {
  const xScale = useXAxisScale()
  const plot = usePlotArea()
  if (!xScale || !plot) return null
  const [x1, x2] = [xScale(start), xScale(end)]
  if (x1 === undefined || x2 === undefined) return null
  const left = clampToPlot(x1, plot)
  const right = clampToPlot(x2, plot)
  if (right <= left) return null

  return (
    <g aria-hidden className="evidence-window-band">
      <rect x={left} y={plot.y} width={right - left} height={plot.height} fill="var(--foreground)" fillOpacity={0.04} />
      {[left, right].map((x, index) => (
        <line key={index} x1={x} x2={x} y1={plot.y} y2={plot.y + plot.height} stroke="var(--muted-foreground)" strokeDasharray="4 3" />
      ))}
      <text x={left + 4} y={plot.y - 4} fontSize={11} fill="var(--muted-foreground)">
        {label}
      </text>
    </g>
  )
}

/** A message across the plot when nothing can be drawn, so an empty axis never reads as zero. */
function EmptyOverlay({ text }: { text: string }) {
  const plot = usePlotArea()
  if (!plot) return null
  return (
    <text
      aria-hidden
      className="evidence-empty"
      x={plot.x + plot.width / 2}
      y={plot.y + plot.height / 2}
      textAnchor="middle"
      fontSize={12}
      fill="var(--muted-foreground)"
    >
      {text}
    </text>
  )
}

/** Longest end label, in characters; the full name is in the legend and caption. */
const END_LABEL_MAX = 16
const END_LABEL_GAP = 13

function shortLabel(label: string): string {
  return label.length > END_LABEL_MAX ? `${label.slice(0, END_LABEL_MAX - 1)}…` : label
}

/** Each visible line's name beside its last value (spread apart when lines end close together). */
function EndLabels({ rows, names }: { rows: PlotRow[]; names: string[] }) {
  const xScale = useXAxisScale()
  const yScale = useYAxisScale()
  const plot = usePlotArea()
  if (!xScale || !yScale || !plot) return null

  const anchors = names.flatMap((name) => {
    for (let index = rows.length - 1; index >= 0; index -= 1) {
      const value = rows[index][name]
      if (typeof value === "number") {
        const x = xScale(rows[index].time)
        const y = yScale(value)
        return x === undefined || y === undefined ? [] : [{ name, x, y }]
      }
    }
    return []
  })
  const positions = spreadLabels(
    anchors.map((anchor) => anchor.y),
    END_LABEL_GAP,
    plot.y + 4,
    plot.y + plot.height - 4,
  )

  return (
    <g aria-hidden className="evidence-end-labels">
      {anchors.map((anchor, index) => (
        <text key={anchor.name} x={anchor.x + 8} y={positions[index]} dy={4} fontSize={11} fill="var(--muted-foreground)">
          {shortLabel(metricLabel(anchor.name))}
        </text>
      ))}
    </g>
  )
}

function gapAt(gaps: GapSpan[], time: number): GapSpan | undefined {
  return gaps.find((gap) => gap.start <= time && time <= gap.end)
}

function SeriesTooltip({
  active,
  activeIndex,
  data,
  metrics,
  hidden,
}: TooltipContentProps & { data: SeriesChartData; metrics: SeriesMetricInfo[]; hidden: ReadonlySet<string> }) {
  // By index, not payload: Recharts leaves the payload empty where every value is null (a gap
  // or an empty bucket), and that is exactly where the tooltip has to explain what is missing.
  if (!active || activeIndex == null) return null
  const row: ChartRow | undefined = data.rows[Number(activeIndex)]
  if (!row) return null

  let heading: string
  let detail: string | undefined
  if (row.kind === "raw") {
    heading = formatDateTime(row.time)
    detail = `Snapshot #${row.snapshotId}`
  } else if (row.kind === "bucket") {
    heading = `${formatDateTime(row.start)} – ${formatClockTime(row.end)}`
    detail = `${row.samples} of ${row.expectedSamples} expected snapshots`
  } else {
    const gap = gapAt(data.gaps, row.time)
    heading = gap ? `${formatDateTime(gap.start)} – ${formatClockTime(gap.end)}` : formatDateTime(row.time)
    detail = gap ? `Reporting gap: no snapshots for ${formatDuration(gap.seconds)}` : "Reporting gap"
  }

  return (
    <div className="min-w-48 rounded-md border bg-popover px-3 py-2 text-xs shadow-sm">
      <div className="font-medium text-popover-foreground">{heading}</div>
      {detail && <div className="mb-1.5 text-muted-foreground">{detail}</div>}
      {metrics.map((metric, slot) => {
        if (hidden.has(metric.name)) return null
        const value = rowValue(row, metric.name)
        const reason = missingReason(row, metric.name)
        const range = rowRange(row, metric.name)
        const style = seriesStyle(slot)
        return (
          <div key={metric.name} className="flex items-center justify-between gap-4 py-0.5">
            <span className="inline-flex items-center gap-1.5 text-muted-foreground">
              <svg aria-hidden width="14" height="6">
                <line x1="1" y1="3" x2="13" y2="3" stroke={style.color} strokeWidth="2" strokeDasharray={style.dash} />
              </svg>
              {metricLabel(metric.name)}
            </span>
            <span className="text-right font-medium text-popover-foreground tabular-nums">
              {reason ? MISSING_TEXT[reason] : formatSeriesValue(value, metric.unit)}
              {range && (
                <span className="block font-normal text-muted-foreground">
                  {formatSeriesValue(range[0], metric.unit)} – {formatSeriesValue(range[1], metric.unit)}
                </span>
              )}
            </span>
          </div>
        )
      })}
    </div>
  )
}
