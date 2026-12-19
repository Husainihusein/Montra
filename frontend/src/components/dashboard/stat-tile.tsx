import type { LucideIcon } from "lucide-react"
import type { ReactNode } from "react"

import { StatusLabel } from "@/components/dashboard/status-label"
import { meterColorClass, type Status } from "@/lib/thresholds"
import { cn } from "@/lib/utils"

interface StatTileProps {
  label: string
  icon: LucideIcon
  /** The headline figure, already formatted (e.g. "7.5%"). */
  value: ReactNode
  /** Supporting line under the figure (e.g. "3.2 GB of 15.5 GB"). */
  detail?: ReactNode
  /** 0–100: draws a thin usage meter. */
  meterPercent?: number
  status?: Status
  className?: string
}

/** One headline metric: label, value, optional meter and status. Used in the KPI strip. */
export function StatTile({
  label,
  icon: Icon,
  value,
  detail,
  meterPercent,
  status,
  className,
}: StatTileProps) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-2 px-4 py-3.5", className)}>
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <Icon aria-hidden className="size-3.5" />
          {label}
        </span>
        {status && <StatusLabel status={status} />}
      </div>

      <div className="text-2xl leading-none font-semibold tracking-tight tabular-nums">{value}</div>

      {meterPercent !== undefined && (
        <div
          role="meter"
          aria-label={`${label} usage`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(meterPercent)}
          className="h-1 overflow-hidden rounded-full bg-muted"
        >
          <div
            className={cn("h-full rounded-full", meterColorClass(status ?? "ok"))}
            style={{ width: `${Math.min(100, Math.max(0, meterPercent))}%` }}
          />
        </div>
      )}

      {detail !== undefined && (
        <div className="truncate text-xs text-muted-foreground tabular-nums">{detail}</div>
      )}
    </div>
  )
}
