import { CircleAlert, CircleSlash, Unplug } from "lucide-react"
import type { ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

/** Placeholder shapes matching the dashboard layout while the first data loads. */
export function DashboardSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading metrics" className="flex flex-col gap-3">
      <Skeleton className="h-5 w-96 max-w-full" />
      <Skeleton className="h-28 w-full rounded-lg" />
      <div className="grid gap-3 lg:grid-cols-2">
        {Array.from({ length: 4 }, (_, index) => (
          <Skeleton key={index} className="h-72 rounded-lg" />
        ))}
      </div>
    </div>
  )
}

function Message({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div role="status" className="flex flex-col items-center gap-3 rounded-lg border bg-panel px-6 py-16 text-center">
      <div className="text-muted-foreground">{icon}</div>
      <h2 className="text-sm font-medium">{title}</h2>
      <div className="max-w-md text-sm text-muted-foreground">{children}</div>
    </div>
  )
}

/** The backend works but has no snapshots yet (GET /latest returned 404). */
export function EmptyState() {
  return (
    <Message icon={<CircleSlash className="size-6" />} title="No metrics yet">
      <p>Start the Montra agent on a Linux machine and this dashboard will fill in automatically.</p>
      <pre className="mt-4 rounded-md border bg-muted px-3 py-2 text-left font-mono text-xs text-foreground">
        cd agent && source .venv/bin/activate{"\n"}python system_info.py
      </pre>
    </Message>
  )
}

/** The backend could not be reached at all. */
export function BackendUnreachable({ lastUpdated }: { lastUpdated?: string }) {
  return (
    <Message icon={<Unplug className="size-6" />} title="Backend unreachable">
      <p>
        The dashboard can't reach the Montra API. Check that the backend is running on port 8000.
        It will reconnect automatically.
      </p>
      {lastUpdated && <p className="mt-2 text-xs">Last successful update: {lastUpdated}</p>}
    </Message>
  )
}

/**
 * GET /api/v1/thresholds failed. The metrics are still real, so the dashboard keeps showing
 * them, but without ok / warning / critical labels: guessing a status would be worse than none.
 */
export function ThresholdsUnavailable({
  reason,
  onRetry,
  retrying,
}: {
  reason: string
  onRetry: () => void
  retrying: boolean
}) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border px-3 py-2 text-xs">
      <CircleAlert aria-hidden className="size-4 text-status-warning" />
      <p className="min-w-0 flex-1 text-muted-foreground">
        <span className="font-medium text-foreground">Health thresholds unavailable.</span> Metrics are
        live, but warning and critical statuses are hidden until thresholds load ({reason}). Retrying
        automatically.
      </p>
      <Button variant="outline" size="xs" onClick={onRetry} disabled={retrying}>
        {retrying ? "Retrying…" : "Retry now"}
      </Button>
    </div>
  )
}
