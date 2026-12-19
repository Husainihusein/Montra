import { Server } from "lucide-react"

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import type { RefreshInterval } from "@/hooks/use-metrics"
import { REFRESH_INTERVALS, TIME_RANGES } from "@/lib/dashboard-options"
import { cn } from "@/lib/utils"

export type ConnectionState = "live" | "paused" | "offline" | "connecting" | "waiting"

interface DashboardToolbarProps {
  hostname?: string
  limit: number
  onLimitChange: (limit: number) => void
  refreshInterval: RefreshInterval
  onRefreshIntervalChange: (interval: RefreshInterval) => void
  connection: ConnectionState
}

/** Dashboard controls: host on the left; time range, refresh and connection on the right.
 * These only affect the dashboard, so they live on its page rather than in the app header. */
export function DashboardToolbar({
  hostname,
  limit,
  onLimitChange,
  refreshInterval,
  onRefreshIntervalChange,
  connection,
}: DashboardToolbarProps) {
  return (
    <div role="group" aria-label="Dashboard controls" className="flex min-h-8 flex-wrap items-center gap-2">
      {hostname && (
        <span className="inline-flex min-w-0 items-center gap-1.5 text-sm text-muted-foreground">
          <Server aria-hidden className="size-3.5 shrink-0" />
          <span className="truncate">{hostname}</span>
        </span>
      )}

      <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
        <Select value={String(limit)} onValueChange={(value) => onLimitChange(Number(value))}>
          <SelectTrigger size="sm" aria-label="Time range" className="w-auto gap-2 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent align="end" position="popper">
            {TIME_RANGES.map((range) => (
              <SelectItem key={range.limit} value={String(range.limit)} className="text-xs">
                {range.label}
                <span className="hidden text-muted-foreground sm:inline">{range.hint}</span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Select
          value={String(refreshInterval)}
          onValueChange={(value) => onRefreshIntervalChange(Number(value) as RefreshInterval)}
        >
          <SelectTrigger size="sm" aria-label="Refresh interval" className="w-auto gap-2 text-xs">
            <span className="hidden text-muted-foreground sm:inline">Refresh</span>
            <SelectValue />
          </SelectTrigger>
          <SelectContent align="end" position="popper">
            {REFRESH_INTERVALS.map((interval) => (
              <SelectItem key={interval.value} value={String(interval.value)} className="text-xs">
                {interval.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <ConnectionIndicator state={connection} />
      </div>
    </div>
  )
}

const CONNECTION = {
  live: { label: "Live", dot: "bg-status-ok" },
  paused: { label: "Paused", dot: "bg-muted-foreground" },
  offline: { label: "Offline", dot: "bg-status-critical" },
  connecting: { label: "Connecting", dot: "bg-muted-foreground animate-pulse" },
  waiting: { label: "Waiting for data", dot: "bg-muted-foreground" },
} as const

function ConnectionIndicator({ state }: { state: ConnectionState }) {
  const { label, dot } = CONNECTION[state]
  return (
    <span role="status" className="inline-flex items-center gap-1.5 px-1 text-xs text-muted-foreground">
      <span aria-hidden className={cn("size-1.5 rounded-full", dot)} />
      {label}
    </span>
  )
}
