import { CircleAlert, CircleCheck, CircleHelp, Info, OctagonAlert, type LucideIcon } from "lucide-react"

import type { InvestigationStatus } from "@/api/types"
import { STATUS_COPY } from "@/lib/investigation-status"
import { cn } from "@/lib/utils"

/** Icon and icon colour per status. Each status has its own shape, so colour is never the only cue. */
const STATUS_ICON: Record<InvestigationStatus, { icon: LucideIcon; color: string }> = {
  critical: { icon: OctagonAlert, color: "text-status-critical" },
  warning: { icon: CircleAlert, color: "text-status-warning-strong" },
  info: { icon: Info, color: "text-status-info" },
  ok: { icon: CircleCheck, color: "text-status-ok-strong" },
  unknown: { icon: CircleHelp, color: "text-status-unknown" },
}

/**
 * An investigation status as an icon plus a text label. The label uses normal text colour
 * (4.5:1 or better); only the icon carries the status colour (3:1 or better).
 */
export function StatusBadge({ status, className }: { status: InvestigationStatus; className?: string }) {
  const { label, description } = STATUS_COPY[status]
  const { icon: Icon, color } = STATUS_ICON[status]
  return (
    <span
      data-status={status}
      title={description}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap text-foreground",
        className,
      )}
    >
      <Icon aria-hidden className={cn("size-3.5 shrink-0", color)} />
      {label}
    </span>
  )
}
