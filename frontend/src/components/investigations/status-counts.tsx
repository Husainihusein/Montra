import { Fragment } from "react"

import type { StatusCounts as Counts } from "@/api/types"
import { INVESTIGATION_STATUSES, STATUS_COPY } from "@/lib/investigation-status"
import { cn } from "@/lib/utils"

/**
 * How many findings had each status, as visible text ("2 Info, 10 OK, 1 Unknown"), most
 * severe first. Statuses with no findings are left out; unknown is always shown when present.
 */
export function StatusCounts({ counts, className }: { counts: Counts; className?: string }) {
  const present = INVESTIGATION_STATUSES.filter((status) => counts[status] > 0)
  if (present.length === 0) return <span className={cn("text-xs text-muted-foreground", className)}>No findings</span>
  return (
    <span className={cn("text-xs text-muted-foreground tabular-nums", className)}>
      {present.map((status, index) => (
        <Fragment key={status}>
          {index > 0 && ", "}
          <span className={status === "unknown" ? "font-medium text-foreground" : undefined}>
            {counts[status]} {STATUS_COPY[status].label}
          </span>
        </Fragment>
      ))}
    </span>
  )
}
