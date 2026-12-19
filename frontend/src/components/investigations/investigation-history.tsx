import { ChevronRight, CircleAlert, History, Unplug } from "lucide-react"
import type { ReactNode } from "react"
import { Link } from "react-router"

import { isUnreachable } from "@/api/investigations"
import type { InvestigationSummary } from "@/api/types"
import { StatusBadge } from "@/components/investigations/status-badge"
import { StatusCounts } from "@/components/investigations/status-counts"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useInvestigations } from "@/hooks/use-investigations"
import { useNow } from "@/hooks/use-now"
import { formatDateTime, formatRelativeTime } from "@/lib/format"
import { scopeLabel } from "@/lib/investigation-options"
import { formatWindow, formatWindowLength } from "@/lib/time-window"

/** Recent investigations across hosts, newest first; each opens its result. */
export function InvestigationHistory() {
  const list = useInvestigations()
  const now = useNow()

  if (list.isPending) {
    return (
      <div aria-busy="true" aria-label="Loading investigations" className="flex flex-col gap-2 px-2">
        {Array.from({ length: 3 }, (_, index) => (
          <Skeleton key={index} className="h-16 rounded-md" />
        ))}
      </div>
    )
  }

  if (list.isError) {
    const unreachable = isUnreachable(list.error)
    return (
      <Notice
        icon={unreachable ? <Unplug className="size-5" /> : <CircleAlert className="size-5" />}
        title={unreachable ? "Backend unreachable" : "Couldn't load the history"}
        role="alert"
      >
        <p>
          {unreachable
            ? "Montra can't reach its backend, so past investigations can't be listed. Check that the backend is running on port 8000."
            : list.error.message}
        </p>
        <Button variant="outline" size="xs" className="mt-3" onClick={() => void list.refetch()} disabled={list.isFetching}>
          {list.isFetching ? "Retrying…" : "Try again"}
        </Button>
      </Notice>
    )
  }

  if (list.data.length === 0) {
    return (
      <Notice icon={<History className="size-5" />} title="No investigations yet" role="status">
        <p>Run one with the form. Every investigation is stored, so you can come back to its findings later.</p>
      </Notice>
    )
  }

  return (
    <ul aria-label="Recent investigations" className="flex flex-col gap-1.5 px-2">
      {list.data.map((investigation) => (
        <li key={investigation.id}>
          <HistoryRow investigation={investigation} now={now} />
        </li>
      ))}
    </ul>
  )
}

function HistoryRow({ investigation, now }: { investigation: InvestigationSummary; now: number }) {
  const minutes = Math.round((Date.parse(investigation.window_end) - Date.parse(investigation.window_start)) / 60_000)
  const requested = Date.parse(investigation.requested_at)
  return (
    <Link
      to={`/investigations/${investigation.id}`}
      className="group flex items-center gap-3 rounded-md border px-3 py-2.5 transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
    >
      <div className="flex min-w-0 flex-1 flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-4">
        <StatusBadge status={investigation.overall_status} className="self-start sm:w-24 sm:justify-center sm:self-center" />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="truncate text-sm font-medium">
            {scopeLabel(investigation.scope)} · {formatWindowLength(minutes)}{" "}
            <span className="font-normal text-muted-foreground">on {investigation.hostname}</span>
          </span>
          <span className="text-xs text-muted-foreground">{formatWindow(investigation.window_start, investigation.window_end)}</span>
        </div>
        <div className="flex flex-col gap-0.5 sm:items-end sm:text-right">
          <StatusCounts counts={investigation.status_counts} />
          <span className="text-xs text-muted-foreground">
            #{investigation.id} · <time dateTime={investigation.requested_at}>{formatRelativeTime(investigation.requested_at, now)}</time>{" "}
            <span className="sr-only">({formatDateTime(requested)})</span> · engine {investigation.engine_version}
          </span>
        </div>
      </div>
      <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
    </Link>
  )
}

function Notice({ icon, title, role, children }: { icon: ReactNode; title: string; role: "status" | "alert"; children: ReactNode }) {
  return (
    <div role={role} className="mx-2 flex flex-col items-center gap-2 rounded-md border border-dashed px-6 py-10 text-center">
      <div aria-hidden className="text-muted-foreground">{icon}</div>
      <h3 className="text-sm font-medium">{title}</h3>
      <div className="flex max-w-sm flex-col items-center text-xs text-muted-foreground">{children}</div>
    </div>
  )
}
