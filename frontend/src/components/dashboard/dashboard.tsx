import { ArrowDown, ArrowUp, Cpu, HardDrive, MemoryStick, Network } from "lucide-react"
import { useMemo, useState, type ReactNode } from "react"

import { NetworkError, isNotFound } from "@/api/client"
import type { MetricSnapshot, Thresholds } from "@/api/types"
import { HostSummary } from "@/components/dashboard/host-summary"
import { Panel } from "@/components/dashboard/panel"
import { RecentSamplesTable } from "@/components/dashboard/recent-samples-table"
import { StatTile } from "@/components/dashboard/stat-tile"
import {
  BackendUnreachable,
  DashboardSkeleton,
  EmptyState,
  ThresholdsUnavailable,
} from "@/components/dashboard/states"
import { TimeSeriesChart, type ChartSeries } from "@/components/dashboard/time-series-chart"
import { AppHeader, type ConnectionState } from "@/components/layout/app-header"
import {
  useDefaultHost,
  useLatestSnapshot,
  useMetricHistory,
  type RefreshInterval,
} from "@/hooks/use-metrics"
import { useNow } from "@/hooks/use-now"
import { useThresholds } from "@/hooks/use-thresholds"
import { TIME_RANGES } from "@/lib/dashboard-options"
import {
  formatBytes,
  formatDateTime,
  formatGb,
  formatPercent,
  formatThroughput,
  throughputAxis,
} from "@/lib/format"
import { toChartPoints } from "@/lib/series"
import { statusFor } from "@/lib/thresholds"

const PERCENT_DOMAIN: [number, number] = [0, 100]
const axisPercent = (value: number) => `${value}%`

const CPU_SERIES: ChartSeries[] = [{ key: "cpu", label: "CPU", color: "var(--chart-1)" }]
const MEMORY_SERIES: ChartSeries[] = [{ key: "memory", label: "Memory", color: "var(--chart-1)" }]
const DISK_SERIES: ChartSeries[] = [{ key: "disk", label: "Disk", color: "var(--chart-1)" }]
// Fixed slot order: download = slot 1 (blue), upload = slot 2 (orange).
const NETWORK_SERIES: ChartSeries[] = [
  { key: "download", label: "Download", color: "var(--chart-1)" },
  { key: "upload", label: "Upload", color: "var(--chart-2)" },
]


export function Dashboard() {
  const [limit, setLimit] = useState<number>(TIME_RANGES[0].limit)
  const [refreshInterval, setRefreshInterval] = useState<RefreshInterval>(5000)
  const now = useNow()

  const defaultHost = useDefaultHost(refreshInterval)
  const hostname = defaultHost.data
  const latest = useLatestSnapshot(hostname, refreshInterval)
  const history = useMetricHistory(hostname, limit, refreshInterval)
  const thresholds = useThresholds()

  // Charts show the selected window (limit x the agent's interval), not every returned sample.
  const points = useMemo(() => toChartPoints(history.data ?? [], limit), [history.data, limit])

  const unreachable =
    [defaultHost.error, latest.error, history.error].some((error) => error instanceof NetworkError)
  const noData = isNotFound(defaultHost.error)
  const connection: ConnectionState = unreachable
    ? "offline"
    : noData
      ? "waiting"
      : !latest.data
        ? "connecting"
        : refreshInterval === 0
          ? "paused"
          : "live"

  let body
  if (unreachable && !latest.data) {
    body = <BackendUnreachable />
  } else if (noData) {
    body = <EmptyState />
  } else if (!latest.data || thresholds.isPending) {
    // isPending covers only the first load and its automatic retries (a few seconds);
    // once those fail the query is in its error state and the dashboard renders below.
    body = <DashboardSkeleton />
  } else {
    body = (
      <DashboardContent
        snapshot={latest.data}
        history={history.data ?? []}
        points={points}
        now={now}
        unreachableSince={unreachable ? latest.dataUpdatedAt : undefined}
        thresholds={thresholds.data}
        thresholdsProblem={
          thresholds.isError ? (
            <ThresholdsUnavailable
              reason={thresholds.error.message}
              onRetry={() => void thresholds.refetch()}
              retrying={thresholds.isFetching}
            />
          ) : undefined
        }
      />
    )
  }

  return (
    <div className="min-h-svh">
      <AppHeader
        hostname={hostname}
        limit={limit}
        onLimitChange={setLimit}
        refreshInterval={refreshInterval}
        onRefreshIntervalChange={setRefreshInterval}
        connection={connection}
      />
      <main className="mx-auto flex max-w-[1600px] flex-col gap-3 px-4 py-4 sm:px-6">{body}</main>
    </div>
  )
}

interface DashboardContentProps {
  snapshot: MetricSnapshot
  history: MetricSnapshot[]
  points: ReturnType<typeof toChartPoints>
  now: number
  /** Set when the backend stopped answering after data had loaded. */
  unreachableSince?: number
  /** Undefined when GET /api/v1/thresholds failed: tiles then show no status. */
  thresholds?: Thresholds
  /** Shown above the metrics when thresholds could not be loaded. */
  thresholdsProblem?: ReactNode
}

function DashboardContent({
  snapshot,
  history,
  points,
  now,
  unreachableSince,
  thresholds,
  thresholdsProblem,
}: DashboardContentProps) {
  const { cpu, memory, disk, network } = snapshot
  const networkAxis = throughputAxis(
    Math.max(0, ...points.flatMap((point) => [point.download ?? 0, point.upload ?? 0])),
  )

  return (
    <>
      {unreachableSince !== undefined && (
        <div role="alert" className="rounded-md border px-3 py-2 text-xs text-muted-foreground">
          <span className="font-medium text-foreground">Backend unreachable.</span> Showing data from{" "}
          {formatDateTime(unreachableSince)}; retrying automatically.
        </div>
      )}

      {thresholdsProblem}

      <HostSummary snapshot={snapshot} now={now} />

      {/*
        KPI strip: one bordered block split into tiles, rather than four separate cards.
        The 1px gap shows the border colour behind the tiles, giving hairline dividers
        at every breakpoint (1, 2 or 4 columns).
      */}
      <div className="grid grid-cols-1 gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-2 lg:grid-cols-4 [&>*]:bg-panel">
        <StatTile
          label="CPU"
          icon={Cpu}
          value={formatPercent(cpu.usage_percent)}
          meterPercent={cpu.usage_percent}
          status={thresholds && statusFor(thresholds, "cpu", cpu.usage_percent)}
          detail={`${cpu.logical_cores} logical cores`}
        />
        <StatTile
          label="Memory"
          icon={MemoryStick}
          value={formatPercent(memory.usage_percent)}
          meterPercent={memory.usage_percent}
          status={thresholds && statusFor(thresholds, "memory", memory.usage_percent)}
          detail={`${formatGb(memory.used_gb)} of ${formatGb(memory.total_gb)} · ${formatGb(memory.available_gb)} available`}
        />
        <StatTile
          label={`Disk ${disk.path}`}
          icon={HardDrive}
          value={formatPercent(disk.usage_percent)}
          meterPercent={disk.usage_percent}
          status={thresholds && statusFor(thresholds, "disk", disk.usage_percent)}
          detail={`${formatGb(disk.used_gb)} of ${formatGb(disk.total_gb)} · ${formatGb(disk.free_gb)} free`}
        />
        <StatTile
          label="Network"
          icon={Network}
          value={
            <div className="flex flex-col gap-1.5 text-lg">
              <span className="inline-flex items-center gap-1.5">
                <ArrowDown aria-label="Download" className="size-4 text-muted-foreground" />
                {formatThroughput(network.download_mb_s)}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <ArrowUp aria-label="Upload" className="size-4 text-muted-foreground" />
                {formatThroughput(network.upload_mb_s)}
              </span>
            </div>
          }
          detail={`${formatBytes(network.bytes_received)} received · ${formatBytes(network.bytes_sent)} sent`}
        />
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <Panel title="CPU usage" aside={formatPercent(cpu.usage_percent)}>
          <TimeSeriesChart data={points} series={CPU_SERIES} formatValue={formatPercent} formatAxis={axisPercent} yDomain={PERCENT_DOMAIN} />
        </Panel>
        <Panel title="Memory usage" aside={formatPercent(memory.usage_percent)}>
          <TimeSeriesChart data={points} series={MEMORY_SERIES} formatValue={formatPercent} formatAxis={axisPercent} yDomain={PERCENT_DOMAIN} />
        </Panel>
        <Panel title={`Network throughput (${networkAxis.unit})`}>
          <TimeSeriesChart data={points} series={NETWORK_SERIES} formatValue={formatThroughput} formatAxis={networkAxis.formatTick} />
        </Panel>
        <Panel title={`Disk usage ${disk.path}`} aside={formatPercent(disk.usage_percent)}>
          <TimeSeriesChart data={points} series={DISK_SERIES} formatValue={formatPercent} formatAxis={axisPercent} yDomain={PERCENT_DOMAIN} />
        </Panel>
      </div>

      <Panel title="Recent samples" aside={`${history.length} loaded`}>
        <RecentSamplesTable snapshots={history} />
      </Panel>
    </>
  )
}
