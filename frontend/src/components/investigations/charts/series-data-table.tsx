import { useId, useState } from "react"

import type { SeriesMetricInfo } from "@/api/types"
import { Button } from "@/components/ui/button"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { formatClockTime, formatDateTime } from "@/lib/format"
import { metricLabel } from "@/lib/metric-catalog"
import { missingReason, type ChartRow, type SeriesChartData } from "@/lib/series-chart-data"
import { formatDuration, formatSeriesValue } from "@/lib/series-format"

import { MISSING_TEXT } from "./series-style"

type TableEntry =
  | { kind: "row"; time: number; row: Exclude<ChartRow, { kind: "break" }> }
  | { kind: "gap"; time: number; start: number; end: number; seconds: number }

/** Snapshots or buckets, with the listed reporting gaps in their place in time. */
function tableEntries(data: SeriesChartData): TableEntry[] {
  const entries: TableEntry[] = []
  for (const row of data.rows) {
    if (row.kind === "raw") entries.push({ kind: "row", time: row.time, row })
    if (row.kind === "bucket") entries.push({ kind: "row", time: row.start, row })
  }
  for (const gap of data.gaps) entries.push({ kind: "gap", time: gap.start, ...gap })
  return entries.sort((a, b) => a.time - b.time)
}

/**
 * The text alternative to a chart: every snapshot (or bucket) and every listed gap, with the same
 * wording for missing values as the tooltip. Built only when opened, since a window can hold
 * up to a thousand rows.
 */
export function SeriesDataTable({ data, metrics }: { data: SeriesChartData; metrics: SeriesMetricInfo[] }) {
  const [open, setOpen] = useState(false)
  const regionId = useId()
  const bucketed = data.resolution === "bucketed"

  return (
    <div className="flex flex-col gap-2">
      <Button
        type="button"
        variant="link"
        size="sm"
        className="self-start px-0"
        aria-expanded={open}
        aria-controls={regionId}
        onClick={() => setOpen((value) => !value)}
      >
        {open ? "Hide data table" : "Show data table"}
      </Button>
      <div id={regionId} hidden={!open}>
        {open && (
          <div className="max-h-80 overflow-auto rounded-md border">
            <Table className="text-xs">
              <TableCaption className="sr-only">
                {bucketed
                  ? `Average, lowest and highest value per ${formatDuration(data.bucketSeconds ?? 0)} bucket, with reporting gaps`
                  : "Every snapshot in the range, with reporting gaps"}
              </TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead>{bucketed ? "Bucket" : "Time"}</TableHead>
                  <TableHead>{bucketed ? "Snapshots" : "Snapshot"}</TableHead>
                  {metrics.map((metric) => (
                    <TableHead key={metric.name}>
                      {metricLabel(metric.name)}
                      {bucketed && <span className="font-normal text-muted-foreground"> (avg, lowest–highest)</span>}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {tableEntries(data).map((entry, index) =>
                  entry.kind === "gap" ? (
                    <TableRow key={`gap-${index}`} className="bg-muted/50">
                      <TableCell className="whitespace-nowrap">
                        {formatDateTime(entry.start)} – {formatClockTime(entry.end)}
                      </TableCell>
                      <TableCell colSpan={metrics.length + 1} className="text-muted-foreground">
                        Reporting gap: no snapshots for {formatDuration(entry.seconds)}
                      </TableCell>
                    </TableRow>
                  ) : (
                    <DataRow key={index} row={entry.row} metrics={metrics} />
                  ),
                )}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </div>
  )
}

function DataRow({ row, metrics }: { row: Exclude<ChartRow, { kind: "break" }>; metrics: SeriesMetricInfo[] }) {
  if (row.kind === "raw") {
    return (
      <TableRow>
        <TableCell className="whitespace-nowrap tabular-nums">{formatDateTime(row.time)}</TableCell>
        <TableCell className="tabular-nums">#{row.snapshotId}</TableCell>
        {metrics.map((metric) => {
          const value = row.values[metric.name] ?? null
          return (
            <TableCell key={metric.name} className={value === null ? "text-muted-foreground" : "tabular-nums"}>
              {value === null ? MISSING_TEXT["not-recorded"] : formatSeriesValue(value, metric.unit)}
            </TableCell>
          )
        })}
      </TableRow>
    )
  }
  return (
    <TableRow>
      <TableCell className="whitespace-nowrap tabular-nums">
        {formatDateTime(row.start)} – {formatClockTime(row.end)}
      </TableCell>
      <TableCell className="tabular-nums">
        {row.samples} of {row.expectedSamples} expected
      </TableCell>
      {metrics.map((metric) => {
        const reason = missingReason(row, metric.name)
        const stats = row.values[metric.name]
        if (reason || !stats || stats.avg === null) {
          return (
            <TableCell key={metric.name} className="text-muted-foreground">
              {MISSING_TEXT[reason ?? "not-recorded"]}
            </TableCell>
          )
        }
        return (
          <TableCell key={metric.name} className="tabular-nums">
            {formatSeriesValue(stats.avg, metric.unit)}
            <span className="text-muted-foreground">
              {" "}
              ({formatSeriesValue(stats.min, metric.unit)} – {formatSeriesValue(stats.max, metric.unit)})
            </span>
          </TableCell>
        )
      })}
    </TableRow>
  )
}
