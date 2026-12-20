/**
 * Which metric series a finding's evidence points to, which window to request, and where the
 * snapshot a finding cites is in the returned data. Pure functions: no fetching, no drawing.
 *
 * Snapshots are matched only by `snapshot_id`, never by timestamp. A finding's snapshot
 * timestamp is used for one thing only: choosing the window to zoom into, so the exact snapshot
 * can then be found by id.
 */

import { isSeriesMetric, type MetricSeriesParams } from "@/api/metrics"
import type {
  Finding,
  InvestigationResponse,
  MetricSeriesResponse,
  RawSeriesPoint,
  SeriesMetric,
  SeriesMetricInfo,
} from "@/api/types"

/**
 * max_points for investigation charts: 15-minute and 1-hour windows come back as raw snapshots
 * (so a cited snapshot can be marked directly); 6- and 24-hour windows come back in buckets.
 */
export const INVESTIGATION_MAX_POINTS = 1000
/** The series API accepts at most 8 metrics per request. */
export const MAX_SERIES_METRICS = 8
/** Half the width of the "around the snapshot" range: ±5 minutes, about 100 expected samples. */
export const SNAPSHOT_RANGE_HALF_MS = 5 * 60_000

/**
 * The chartable metrics a finding's series and snapshot references name, in the order they
 * appear, without repeats. A snapshot reference's metric is included even without a series
 * reference for it (e.g. the disk I/O finding cites its peak on the derived disk_iops), so the
 * cited snapshot has a line to sit on. Metrics the series API can't chart (per-interface
 * network counters, or names from an engine this frontend doesn't know) are left out.
 */
export function chartableMetrics(finding: Pick<Finding, "evidence_refs">): SeriesMetric[] {
  const metrics: SeriesMetric[] = []
  for (const ref of finding.evidence_refs) {
    if ((ref.kind === "series" || ref.kind === "snapshot") && isSeriesMetric(ref.metric) && !metrics.includes(ref.metric)) {
      metrics.push(ref.metric)
    }
  }
  return metrics.slice(0, MAX_SERIES_METRICS)
}

/** A snapshot a finding cites (e.g. the peak), on a metric that can be charted. */
export interface SnapshotTarget {
  snapshotId: number
  metric: SeriesMetric
  /** Recorded time: only used to choose a window to zoom into, never to place a marker. */
  timestamp: string | null
  /** The value the investigation recorded (rounded), for comparison only. */
  recordedValue: number | null
  note: string | null
}

export function snapshotTargets(finding: Pick<Finding, "evidence_refs">): SnapshotTarget[] {
  return finding.evidence_refs.flatMap((ref) =>
    ref.kind === "snapshot" && ref.snapshot_id !== null && isSeriesMetric(ref.metric)
      ? [{ snapshotId: ref.snapshot_id, metric: ref.metric, timestamp: ref.timestamp, recordedValue: ref.value, note: ref.note }]
      : [],
  )
}

/** The cited snapshot the "around snapshot" range zooms into: the first one with a time. */
export function zoomTarget(finding: Pick<Finding, "evidence_refs">): SnapshotTarget | undefined {
  return snapshotTargets(finding).find((target) => target.timestamp !== null && !Number.isNaN(Date.parse(target.timestamp)))
}

/**
 * window: the investigation's own window (the default).
 * context: the same window with one window length added on each side.
 * snapshot: ±5 minutes around the finding's cited snapshot, which comes back as raw data, so
 * the snapshot can be matched by id even when the whole window is bucketed.
 */
export type ChartRange = "window" | "context" | "snapshot"

export function availableRanges(finding: Pick<Finding, "evidence_refs">): ChartRange[] {
  return zoomTarget(finding) ? ["window", "context", "snapshot"] : ["window", "context"]
}

/** The range named in the URL, or "window" when it is missing, unknown or not available. */
export function parseChartRange(value: string | null, finding: Pick<Finding, "evidence_refs">): ChartRange {
  return availableRanges(finding).find((range) => range === value) ?? "window"
}

export interface TimeWindow {
  /** ISO 8601 with a timezone; start inclusive, end exclusive. */
  start: string
  end: string
}

type InvestigationWindow = Pick<InvestigationResponse, "window_start" | "window_end">

/**
 * The time window a range covers. `loadTimeMs` is captured once when the page loads, so the
 * window (and therefore the query key) does not change on every render; nothing extends past it.
 *
 * - window: the investigation's stored start and end, passed through unchanged (microseconds
 *   included), since every series reference a rule records uses exactly that window.
 * - context: computed in milliseconds (JavaScript dates have no microseconds); the end is never
 *   earlier than the investigation's own end, so the investigation window is always inside.
 * - snapshot: undefined when the finding cites no snapshot with a time.
 */
export function rangeWindow(
  range: ChartRange,
  investigation: InvestigationWindow,
  finding: Pick<Finding, "evidence_refs">,
  loadTimeMs: number,
): TimeWindow | undefined {
  if (range === "window") return { start: investigation.window_start, end: investigation.window_end }

  if (range === "context") {
    const start = Date.parse(investigation.window_start)
    const end = Date.parse(investigation.window_end)
    const length = end - start
    const contextEnd = Math.max(end, Math.min(end + length, loadTimeMs))
    return { start: new Date(start - length).toISOString(), end: new Date(contextEnd).toISOString() }
  }

  const target = zoomTarget(finding)
  if (!target?.timestamp) return undefined
  const center = Date.parse(target.timestamp)
  // The end must stay after the snapshot (the window excludes its end) and not pass load time.
  const end = Math.max(center + 1, Math.min(center + SNAPSHOT_RANGE_HALF_MS, loadTimeMs))
  return { start: new Date(center - SNAPSHOT_RANGE_HALF_MS).toISOString(), end: new Date(end).toISOString() }
}

/** The series request for a finding and range; undefined when there is nothing to chart. */
export function seriesRequest(
  finding: Pick<Finding, "evidence_refs">,
  investigation: InvestigationWindow & Pick<InvestigationResponse, "hostname">,
  range: ChartRange,
  loadTimeMs: number,
): MetricSeriesParams | undefined {
  const metrics = chartableMetrics(finding)
  const window = rangeWindow(range, investigation, finding, loadTimeMs)
  if (metrics.length === 0 || !window) return undefined
  return { hostname: investigation.hostname, metrics, ...window, maxPoints: INVESTIGATION_MAX_POINTS }
}

export type SnapshotLocation =
  /** The snapshot is in the data; `value` is its stored value for the metric (null if missing). */
  | { status: "found"; point: RawSeriesPoint; value: number | null }
  /** The data is in buckets, which carry no snapshot ids: the snapshot can't be pinpointed. */
  | { status: "bucketed" }
  /** Raw data without this snapshot id (outside the range, or no longer stored). */
  | { status: "missing" }

/** Where a cited snapshot is, matched by snapshot_id only. */
export function locateSnapshot(response: MetricSeriesResponse, target: SnapshotTarget): SnapshotLocation {
  if (response.resolution === "bucketed") return { status: "bucketed" }
  const point = response.points.find((candidate) => candidate.snapshot_id === target.snapshotId)
  if (!point) return { status: "missing" }
  return { status: "found", point, value: point.values[target.metric] ?? null }
}

export interface UnitGroup {
  unit: string | null
  metrics: SeriesMetricInfo[]
}

/** Metrics sharing a unit are drawn on one chart; groups keep the order metrics first appear in. */
export function groupByUnit(metrics: SeriesMetricInfo[]): UnitGroup[] {
  const groups: UnitGroup[] = []
  for (const metric of metrics) {
    const group = groups.find((candidate) => candidate.unit === metric.unit)
    if (group) group.metrics.push(metric)
    else groups.push({ unit: metric.unit, metrics: [metric] })
  }
  return groups
}

/** The URL parameter that holds the chart range; the default range ("window") leaves it out. */
export const RANGE_PARAM = "range"

/**
 * The page's query string with the chart range set (or removed, for the default), keeping every
 * other parameter, e.g. ?category=disk&finding=disk.io_activity&range=snapshot.
 */
export function rangeSearch(current: URLSearchParams, range: ChartRange): string {
  const next = new URLSearchParams(current)
  if (range === "window") next.delete(RANGE_PARAM)
  else next.set(RANGE_PARAM, range)
  const text = next.toString()
  return text ? `?${text}` : "?"
}

/** The investigation engine's default gap_factor (a gap is longer than 3 expected intervals). */
const DEFAULT_GAP_FACTOR = 3

/**
 * The gap limit in seconds for breaking lines when the response listed only the longest gaps:
 * the investigation's own gap_factor (from its stored limits) times the expected interval.
 */
export function fallbackGapSeconds(
  investigation: Pick<InvestigationResponse, "evidence_summary">,
  response: Pick<MetricSeriesResponse, "expected_interval_seconds">,
): number {
  const factor = investigation.evidence_summary.limits?.gap_factor
  return (typeof factor === "number" && factor > 0 ? factor : DEFAULT_GAP_FACTOR) * response.expected_interval_seconds
}

/** At most this many lines share one chart: one per validated series colour (--chart-1..3). */
export const MAX_LINES_PER_CHART = 3

/**
 * The charts to draw: metrics grouped by unit (one y axis each, never two), and a group with more
 * lines than there are series colours split into further charts of the same unit. No finding
 * cites more than three metrics of one unit today; the split keeps colours from ever repeating.
 */
export function chartGroups(metrics: SeriesMetricInfo[]): UnitGroup[] {
  return groupByUnit(metrics).flatMap((group) => {
    const charts: UnitGroup[] = []
    for (let index = 0; index < group.metrics.length; index += MAX_LINES_PER_CHART) {
      charts.push({ unit: group.unit, metrics: group.metrics.slice(index, index + MAX_LINES_PER_CHART) })
    }
    return charts
  })
}

/**
 * When the investigation window now holds a different number of snapshots than the
 * investigation used (snapshots that arrived after it ran), both counts; otherwise undefined.
 * Only meaningful for the "window" range, and only when the stored summary recorded a count.
 */
export function sampleDifference(
  response: Pick<MetricSeriesResponse, "samples">,
  investigation: Pick<InvestigationResponse, "evidence_summary">,
  range: ChartRange,
): { now: number; used: number } | undefined {
  const used = investigation.evidence_summary.samples
  if (range !== "window" || used === undefined || used === response.samples) return undefined
  return { now: response.samples, used }
}
