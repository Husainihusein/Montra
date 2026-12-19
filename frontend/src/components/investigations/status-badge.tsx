import { CircleAlert, CircleCheck, CircleHelp, Info, OctagonAlert, type LucideIcon } from "lucide-react"

import type { InvestigationStatus } from "@/api/types"
import { INVESTIGATION_STATUSES, STATUS_COPY } from "@/lib/investigation-status"
import { cn } from "@/lib/utils"

/** Icon and icon colour per status. Each status has its own shape, so colour is never the only cue. */
const STATUS_ICON: Record<InvestigationStatus, { icon: LucideIcon; color: string }> = {
  critical: { icon: OctagonAlert, color: "text-status-critical" },
  warning: { icon: CircleAlert, color: "text-status-warning-strong" },
  info: { icon: Info, color: "text-status-info" },
  ok: { icon: CircleCheck, color: "text-status-ok-strong" },
  unknown: { icon: CircleHelp, color: "text-status-unknown" },
}

interface StatusBadgeProps {
  status: InvestigationStatus
  /** Also show what the status means, as visible text after the badge. */
  showDescription?: boolean
  className?: string
}

/**
 * An investigation status as an icon plus a visible text label. The label uses normal text
 * colour (4.5:1 or better); only the icon carries the status colour (3:1 or better). Nothing
 * depends on hover: the meaning is available as visible text through showDescription or
 * StatusLegend.
 */
export function StatusBadge({ status, showDescription = false, className }: StatusBadgeProps) {
  const { label, description } = STATUS_COPY[status]
  const { icon: Icon, color } = STATUS_ICON[status]
  const badge = (
    <span
      data-status={status}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap text-foreground",
        !showDescription && className,
      )}
    >
      <Icon aria-hidden className={cn("size-3.5 shrink-0", color)} />
      {label}
    </span>
  )
  if (!showDescription) return badge
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-x-2 gap-y-1", className)}>
      {badge}
      <span className="text-xs text-muted-foreground">{description}</span>
    </span>
  )
}

/** What each investigation status means, as visible text (for pages that show statuses). */
export function StatusLegend({ className }: { className?: string }) {
  return (
    <dl aria-label="What the statuses mean" className={cn("grid gap-2 text-xs sm:grid-cols-[auto_1fr] sm:gap-x-3", className)}>
      {INVESTIGATION_STATUSES.map((status) => (
        <div key={status} className="contents">
          <dt>
            <StatusBadge status={status} />
          </dt>
          <dd className="text-muted-foreground sm:self-center">{STATUS_COPY[status].description}</dd>
        </div>
      ))}
    </dl>
  )
}
