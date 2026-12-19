import { RotateCcw } from "lucide-react"
import type { ReactNode } from "react"
import { useNavigate } from "react-router"

import type { InvestigationResponse } from "@/api/types"
import { CreateOutcomeAlert } from "@/components/investigations/create-outcome-alert"
import { OverallMessage } from "@/components/investigations/overall-message"
import { StatusBadge } from "@/components/investigations/status-badge"
import { StatusCounts } from "@/components/investigations/status-counts"
import { Button } from "@/components/ui/button"
import { useCreateInvestigation } from "@/hooks/use-investigations"
import { describeCreateError } from "@/lib/create-outcome"
import { formatDateTime } from "@/lib/format"
import { scopeLabel } from "@/lib/investigation-options"
import { rerunRequest, windowMinutes } from "@/lib/rerun"
import { formatWindow, formatWindowLength } from "@/lib/time-window"

/** "2026-12-19 06:15–06:30 UTC" (both dates in full if the window crosses midnight in UTC). */
function formatUtcWindow(startIso: string, endIso: string): string {
  const start = new Date(startIso).toISOString()
  const end = new Date(endIso).toISOString()
  const day = (iso: string) => iso.slice(0, 10)
  const time = (iso: string) => iso.slice(11, 16)
  return day(start) === day(end)
    ? `${day(start)} ${time(start)}–${time(end)} UTC`
    : `${day(start)} ${time(start)} – ${day(end)} ${time(end)} UTC`
}

/**
 * Who, what and when: overall status as stored, host, scope, window (local and UTC, both as
 * visible text), when it ran and which engine produced it. Two buttons run it again; each
 * creates a new investigation record and leaves this one unchanged.
 */
export function InvestigationHeader({ investigation }: { investigation: InvestigationResponse }) {
  const navigate = useNavigate()
  const create = useCreateInvestigation()
  const outcome = describeCreateError(create.error)

  function rerun(sameWindow: boolean) {
    if (create.isPending) return
    create.mutate(rerunRequest(investigation, sameWindow), {
      onSuccess: (created) => void navigate(`/investigations/${created.id}`),
    })
  }

  return (
    <section aria-label="Investigation summary" className="flex flex-col gap-3 rounded-lg border bg-panel p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="text-lg font-semibold tracking-tight">Investigation #{investigation.id}</h1>
        <StatusBadge status={investigation.overall_status} />
      </div>
      <OverallMessage investigation={investigation} />

      <dl className="grid gap-x-6 gap-y-2 text-xs sm:grid-cols-2 lg:grid-cols-3">
        <Item label="Host" value={investigation.hostname} />
        <Item label="Scope" value={`${scopeLabel(investigation.scope)} · ${formatWindowLength(windowMinutes(investigation))}`} />
        <Item
          label="Window"
          value={
            <>
              {formatWindow(investigation.window_start, investigation.window_end)} (local)
              <br />
              <span className="text-muted-foreground">{formatUtcWindow(investigation.window_start, investigation.window_end)}</span>
            </>
          }
        />
        <Item label="Ran at" value={formatDateTime(Date.parse(investigation.requested_at))} />
        <Item label="Engine" value={`Montra engine ${investigation.engine_version}`} />
        <Item label="All findings" value={<StatusCounts counts={investigation.status_counts} className="text-foreground" />} />
      </dl>

      <div className="flex flex-col gap-2 border-t pt-3">
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => rerun(true)} disabled={create.isPending}>
            <RotateCcw aria-hidden />
            Run again for this window
          </Button>
          <Button variant="outline" size="sm" onClick={() => rerun(false)} disabled={create.isPending}>
            <RotateCcw aria-hidden />
            Run again ending now
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          {create.isPending
            ? "Investigating…"
            : "Each button creates a new investigation record; this one stays as it is. Running the same window again shows whether the result is reproducible."}
        </p>
        {outcome.alert && <CreateOutcomeAlert {...outcome.alert} />}
      </div>
    </section>
  )
}

function Item({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="break-words">{value}</dd>
    </div>
  )
}
