import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  Tooltip,
  XAxis,
  YAxis,
  usePlotArea,
  useXAxisScale,
  useYAxisScale,
} from "recharts"
import type { TooltipContentProps } from "recharts"

import { ChartContainer, ChartLegendContent, type ChartConfig } from "@/components/ui/chart"
import { formatClockTime, formatDateTime } from "@/lib/format"
import { spreadLabels, type ChartPoint } from "@/lib/series"

export type SeriesKey = Exclude<keyof ChartPoint, "time">

export interface ChartSeries {
  key: SeriesKey
  label: string
  /** A theme token, e.g. "var(--chart-1)", so the chart recolours with the theme. */
  color: string
}

interface TimeSeriesChartProps {
  data: ChartPoint[]
  series: ChartSeries[]
  /** Formats values in the tooltip and on the y-axis. */
  formatValue: (value: number) => string
  formatAxis?: (value: number) => string
  /** Fixed y range, e.g. [0, 100] for percentages; omitted means fit to the data. */
  yDomain?: [number, number]
  className?: string
}

/**
 * The one chart component the dashboard uses for every metric over time.
 * A single series is drawn as a line with a faint flat fill; several series as lines with
 * a legend and a name at each line's end, so identity never depends on colour alone.
 */
export function TimeSeriesChart({
  data,
  series,
  formatValue,
  formatAxis = formatValue,
  yDomain,
  className,
}: TimeSeriesChartProps) {
  const config = Object.fromEntries(
    series.map(({ key, label, color }) => [key, { label, color }]),
  ) satisfies ChartConfig
  const multiSeries = series.length > 1

  return (
    <ChartContainer config={config} className={className ?? "aspect-auto h-56 w-full"}>
      <ComposedChart data={data} margin={{ top: 8, right: multiSeries ? 72 : 12, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis
          dataKey="time"
          type="number"
          scale="time"
          domain={["dataMin", "dataMax"]}
          tickFormatter={formatClockTime}
          tickLine={false}
          axisLine={false}
          minTickGap={56}
          tickMargin={8}
        />
        <YAxis
          domain={yDomain ?? [0, "auto"]}
          tickFormatter={formatAxis}
          tickLine={false}
          axisLine={false}
          width={56}
          tickMargin={4}
          tickCount={5}
        />
        <Tooltip
          cursor={{ stroke: "var(--muted-foreground)", strokeWidth: 1 }}
          isAnimationActive={false}
          content={(props) => (
            <SeriesTooltip {...props} series={series} formatValue={formatValue} />
          )}
        />
        {multiSeries && (
          <Legend verticalAlign="top" align="left" content={<ChartLegendContent className="justify-start pb-2 pl-14" />} />
        )}

        {series.map(({ key, label }) =>
          multiSeries ? (
            <Line
              key={key}
              dataKey={key}
              name={label}
              type="monotone"
              stroke={`var(--color-${key})`}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--panel)" }}
              isAnimationActive={false}
            />
          ) : (
            <Area
              key={key}
              dataKey={key}
              name={label}
              type="monotone"
              stroke={`var(--color-${key})`}
              strokeWidth={2}
              fill={`var(--color-${key})`}
              fillOpacity={0.08}
              dot={false}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--panel)" }}
              isAnimationActive={false}
            />
          ),
        )}
        {multiSeries && <EndLabels data={data} series={series} />}
      </ComposedChart>
    </ChartContainer>
  )
}

/** Index of the last point where this series has a value (where its end label goes). */
function lastValueIndex(data: ChartPoint[], key: SeriesKey): number {
  for (let index = data.length - 1; index >= 0; index -= 1) {
    if (data[index][key] != null) return index
  }
  return -1
}

/** Minimum vertical distance between two end labels, in px (11px text + spacing). */
const END_LABEL_GAP = 13

/**
 * Each series' name just right of its line's last point. Rendered as one layer so the
 * labels can be spread apart when lines end close together (e.g. download ≈ upload).
 * Uses the chart's own scales, so positions match the drawn lines exactly.
 */
function EndLabels({ data, series }: { data: ChartPoint[]; series: ChartSeries[] }) {
  const xScale = useXAxisScale()
  const yScale = useYAxisScale()
  const plotArea = usePlotArea()
  if (!xScale || !yScale || !plotArea) return null

  const anchors = series.flatMap(({ key, label }) => {
    const index = lastValueIndex(data, key)
    if (index < 0) return []
    const x = xScale(data[index].time)
    const y = yScale(data[index][key])
    return x === undefined || y === undefined ? [] : [{ key, label, x, y }]
  })
  const positions = spreadLabels(
    anchors.map((anchor) => anchor.y),
    END_LABEL_GAP,
    plotArea.y + 4,
    plotArea.y + plotArea.height - 4,
  )

  return (
    <g aria-hidden>
      {anchors.map((anchor, index) => (
        <text
          key={anchor.key}
          x={anchor.x + 8}
          y={positions[index]}
          dy={4}
          fontSize={11}
          fill="var(--muted-foreground)"
        >
          {anchor.label}
        </text>
      ))}
    </g>
  )
}

function SeriesTooltip({
  active,
  payload,
  series,
  formatValue,
}: TooltipContentProps & { series: ChartSeries[]; formatValue: (value: number) => string }) {
  if (!active || !payload?.length) return null
  const point = payload[0].payload as ChartPoint

  return (
    <div className="min-w-44 rounded-md border bg-popover px-3 py-2 text-xs shadow-sm">
      <div className="mb-1.5 font-medium text-popover-foreground">{formatDateTime(point.time)}</div>
      {series.map(({ key, label }) => {
        const value = point[key]
        return (
          <div key={key} className="flex items-center justify-between gap-4 py-0.5">
            <span className="inline-flex items-center gap-1.5 text-muted-foreground">
              <span aria-hidden className="size-2 rounded-[2px]" style={{ background: `var(--color-${key})` }} />
              {label}
            </span>
            <span className="font-medium text-popover-foreground tabular-nums">
              {value == null ? "No data" : formatValue(value)}
            </span>
          </div>
        )
      })}
    </div>
  )
}
