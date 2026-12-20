import { useMemo } from "react"
import { Link } from "react-router"

import { isNotFound } from "@/api/client"
import { isUnreachable } from "@/api/investigations"
import type { Finding, InvestigationResponse, MetricSeriesResponse } from "@/api/types"
import { useMetricSeries } from "@/hooks/use-metrics"
import {
  availableRanges,
  chartableMetrics,
  chartGroups,
  fallbackGapSeconds,
  locateSnapshot,
  sampleDifference,
  seriesRequest,
  snapshotTargets,
  zoomTarget,
  type ChartRange,
} from "@/lib/evidence-charts"
import { isClientError, retryUnlessClientError } from "@/lib/query-client"
import { toChartData } from "@/lib/series-chart-data"

import { ChartRangeControl, type RangeOption } from "./chart-range-control"
import { ChartError, ChartNotice, ChartSkeleton } from "./chart-states"
import { MetricSeriesChart, type ChartSnapshot } from "./metric-series-chart"

export interface EvidenceChartsProps {
  investigation: InvestigationResponse
  finding: Finding
  /** The range to show, already checked against what the finding offers (parseChartRange). */
  range: ChartRange
  /** The link for another range (keeps the page's other URL parameters). */
  rangeHref: (range: ChartRange) => string
  /** Captured once when the page loads; ranges never extend past it. */
  loadTimeMs: number
}

/**
 * Fetches a finding's metric series for the chosen range and hands them to the presentational
 * charts. All fetching and state choice is here; MetricSeriesChart only draws what it is given.
 */
export function EvidenceCharts({ investigation, finding, range, rangeHref, loadTimeMs }: EvidenceChartsProps) {
  const request = useMemo(
    () => seriesRequest(finding, investigation, range, loadTimeMs),
    [finding, investigation, range, loadTimeMs],
  )
  const query = useMetricSeries(request, { retry: retryUnlessClientError })

  if (chartableMetrics(finding).length === 0) {
    return (
      <ChartNotice>
        {finding.category === "network"
          ? "Per-interface network counters can't be charted yet. The interfaces and values this finding used are listed under where the evidence comes from."
          : finding.evidence_refs.length === 0
            ? "This finding recorded no measurements to chart."
            : "This finding cites no metric series that can be charted. Its evidence is listed under where the evidence comes from."}
      </ChartNotice>
    )
  }

  const zoom = zoomTarget(finding)
  const options: RangeOption[] = availableRanges(finding).map((option) => ({
    range: option,
    label: option === "window" ? "Investigation window" : option === "context" ? "With context" : `Around snapshot #${zoom?.snapshotId}`,
  }))

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <ChartRangeControl options={options} current={range} hrefFor={rangeHref} />
      {query.isError ? (
        <ChartError
          message={errorMessage(query.error, investigation.hostname)}
          onRetry={!isClientError(query.error) ? () => void query.refetch() : undefined}
        />
      ) : query.isPending || query.isPlaceholderData ? (
        // Placeholder data is the previous range's; never show it under the new range's controls.
        <ChartSkeleton />
      ) : (
        <SeriesCharts
          response={query.data}
          investigation={investigation}
          finding={finding}
          range={range}
          snapshotHref={zoom && range !== "snapshot" ? rangeHref("snapshot") : undefined}
          zoomId={zoom?.snapshotId}
        />
      )}
    </div>
  )
}

function SeriesCharts({
  response,
  investigation,
  finding,
  range,
  snapshotHref,
  zoomId,
}: {
  response: MetricSeriesResponse
  investigation: InvestigationResponse
  finding: Finding
  range: ChartRange
  snapshotHref: string | undefined
  zoomId: number | undefined
}) {
  // Memoised on the response, so toggling a line doesn't rebuild every row.
  const data = useMemo(
    () => toChartData(response, { fallbackGapSeconds: fallbackGapSeconds(investigation, response) }),
    [response, investigation],
  )
  // The hook sorts metrics for its cache key, so the response lists them alphabetically; draw
  // them in the finding's own order instead (the order sets each line's colour and dash).
  const groups = useMemo(() => {
    const order: string[] = chartableMetrics(finding)
    const rank = (name: string) => (order.includes(name) ? order.indexOf(name) : order.length)
    return chartGroups([...response.metrics].sort((a, b) => rank(a.name) - rank(b.name)))
  }, [response, finding])
  const targets = snapshotTargets(finding)
  const difference = sampleDifference(response, investigation, range)
  const band =
    range === "context"
      ? { start: Date.parse(investigation.window_start), end: Date.parse(investigation.window_end), label: "Investigation window" }
      : undefined

  return (
    <div className="flex min-w-0 flex-col gap-5">
      {difference && (
        <ChartNotice>
          The window now holds {difference.now} snapshots; the investigation used {difference.used}. Snapshots that
          arrived after it ran are included here.
        </ChartNotice>
      )}
      {groups.map((group, index) => {
        const target = targets.find((candidate) => group.metrics.some((metric) => metric.name === candidate.metric))
        // Matched by snapshot_id only (locateSnapshot); the timestamp never places a marker.
        const snapshot: ChartSnapshot | undefined = target && { target, location: locateSnapshot(response, target) }
        // The zoom link centres on the zoom target, so it is offered only on that snapshot's chart.
        const action =
          target && snapshot?.location.status === "bucketed" && snapshotHref && target.snapshotId === zoomId ? (
            <Link to={snapshotHref} className="font-medium text-foreground underline underline-offset-2">
              Show around snapshot #{target.snapshotId}
            </Link>
          ) : undefined
        return (
          <MetricSeriesChart
            key={`${index}-${group.metrics.map((metric) => metric.name).join(",")}`}
            data={data}
            metrics={group.metrics}
            unit={group.unit}
            snapshot={snapshot}
            snapshotAction={action}
            windowBand={band}
            syncId={`evidence-${finding.rule_id}`}
          />
        )
      })}
    </div>
  )
}

function errorMessage(error: Error, hostname: string): string {
  if (isNotFound(error)) return `Stored metrics for host ${hostname} are no longer available.`
  if (isUnreachable(error)) return "Montra can't reach its backend to load the measurements."
  return `The measurements couldn't be loaded: ${error.message}`
}
