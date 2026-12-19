import { Clock, Cpu, HardDrive, Server, Terminal } from "lucide-react"
import type { LucideIcon } from "lucide-react"

import type { MetricSnapshot } from "@/api/types"
import { formatDateTime, formatRelativeTime } from "@/lib/format"
import { isStale } from "@/lib/thresholds"
import { cn } from "@/lib/utils"

/** One line of host facts above the metrics: identity, hardware and freshness. */
export function HostSummary({ snapshot, now }: { snapshot: MetricSnapshot; now: number }) {
  const stale = isStale(snapshot.timestamp, now)
  const { logical_cores: logical, physical_cores: physical } = snapshot.cpu
  const cores = physical == null ? `${logical} vCPU` : `${logical} vCPU · ${physical} cores`

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs text-muted-foreground">
      <span className="inline-flex items-center gap-1.5 text-sm font-medium text-foreground">
        <Server aria-hidden className="size-4 text-muted-foreground" />
        {snapshot.system.hostname}
      </span>
      <Fact icon={Terminal} text={snapshot.system.os} />
      <Fact icon={Cpu} text={cores} />
      <Fact icon={HardDrive} text={`Disk ${snapshot.disk.path}`} />
      <span className="inline-flex items-center gap-1.5" title={formatDateTime(Date.parse(snapshot.timestamp))}>
        <Clock aria-hidden className="size-3.5" />
        Last report {formatRelativeTime(snapshot.timestamp, now)}
      </span>
      <HostState stale={stale} />
    </div>
  )
}

function Fact({ icon: Icon, text }: { icon: LucideIcon; text: string }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5">
      <Icon aria-hidden className="size-3.5 shrink-0" />
      <span className="truncate">{text}</span>
    </span>
  )
}

/** Online / Stale, as a dot plus a word (never colour alone). */
function HostState({ stale }: { stale: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
      <span
        aria-hidden
        className={cn("size-2 rounded-full", stale ? "bg-status-warning" : "bg-status-ok")}
      />
      {stale ? "Stale" : "Online"}
    </span>
  )
}
