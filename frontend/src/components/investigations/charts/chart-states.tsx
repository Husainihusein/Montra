import { CircleAlert, Info } from "lucide-react"
import type { ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

/** Placeholder while a finding's series loads: the shape of one chart and its caption. */
export function ChartSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading the measurements" className="flex flex-col gap-2">
      <Skeleton className="h-4 w-48 max-w-full" />
      <Skeleton className="h-48 w-full lg:h-60" />
      <Skeleton className="h-3 w-72 max-w-full" />
    </div>
  )
}

/**
 * The series could not be loaded. Shown in place of the charts only, so the rest of the finding
 * stays readable. `onRetry` is left out when retrying can't help.
 */
export function ChartError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border px-3 py-2 text-sm">
      <CircleAlert aria-hidden className="size-4 shrink-0 text-status-critical" />
      <span className="min-w-0 flex-1">{message}</span>
      {onRetry && (
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  )
}

/** A plain note in place of a chart, e.g. a finding with no metric series to draw. */
export function ChartNotice({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-start gap-2 text-sm text-muted-foreground">
      <Info aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>{children}</span>
    </p>
  )
}
