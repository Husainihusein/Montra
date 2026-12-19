import { ChevronRight } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"

import type { Finding, FindingCategory } from "@/api/types"
import { StatusBadge } from "@/components/investigations/status-badge"
import { categoryLabel, categoryStatus, groupFindings, HEALTH_CATEGORIES } from "@/lib/findings"
import { STATUS_COPY } from "@/lib/investigation-status"
import { cn } from "@/lib/utils"

interface FindingListProps {
  /** Health findings (the evidence finding has its own panel). */
  findings: Finding[]
  category: FindingCategory | undefined
  selectedId: string | undefined
  /** The URL search string for a given selection and filter. */
  hrefFor: (selection: { finding?: string; category?: FindingCategory }) => string
  onSelect: () => void
}

/** Findings grouped by what they mean, with category filters. Selection and filter live in the URL. */
export function FindingList({ findings, category, selectedId, hrefFor, onSelect }: FindingListProps) {
  const categories = HEALTH_CATEGORIES.filter((option) => findings.some((finding) => finding.category === option.value))
  const visible = category ? findings.filter((finding) => finding.category === category) : findings
  const groups = groupFindings(visible)
  const selectedIsHealthy = visible.some((finding) => finding.rule_id === selectedId && finding.status === "ok")
  const [healthyOpen, setHealthyOpen] = useState(selectedIsHealthy)

  return (
    <div className="flex flex-col gap-3">
      {categories.length > 1 && (
        <div role="group" aria-label="Filter by category" className="flex flex-wrap gap-1">
          <FilterLink to={hrefFor({})} pressed={!category} label="All" />
          {categories.map((option) => {
            const status = categoryStatus(findings, option.value)
            return (
              <FilterLink
                key={option.value}
                to={hrefFor({ category: option.value })}
                pressed={category === option.value}
                label={option.label}
                detail={status && STATUS_COPY[status].label}
              />
            )
          })}
        </div>
      )}

      {groups.map((group) => {
        const list = (
          <ul className="flex flex-col gap-1">
            {group.findings.map((finding) => (
              <li key={finding.rule_id}>
                <FindingLink finding={finding} selected={finding.rule_id === selectedId} to={hrefFor({ finding: finding.rule_id, category })} onSelect={onSelect} />
              </li>
            ))}
          </ul>
        )
        const heading = (
          <>
            {group.title} <span className="font-normal text-muted-foreground">({group.findings.length})</span>
          </>
        )
        if (group.id === "healthy" && groups.length > 1) {
          return (
            <details
              key={group.id}
              open={healthyOpen || selectedIsHealthy}
              onToggle={(event) => setHealthyOpen(event.currentTarget.open)}
              className="group/healthy"
            >
              <summary className="flex cursor-pointer list-none items-center gap-1 rounded-sm text-xs font-medium focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none">
                <ChevronRight aria-hidden className="size-3.5 transition-transform group-open/healthy:rotate-90" />
                {heading}
              </summary>
              <div className="mt-1.5">{list}</div>
            </details>
          )
        }
        return (
          <section key={group.id} aria-label={group.title} className="flex flex-col gap-1.5">
            <h3 className="text-xs font-medium">{heading}</h3>
            {list}
          </section>
        )
      })}
    </div>
  )
}

function FilterLink({ to, pressed, label, detail }: { to: string; pressed: boolean; label: string; detail?: string }) {
  return (
    <Link
      to={to}
      aria-current={pressed ? "true" : undefined}
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-xs font-medium whitespace-nowrap transition-colors",
        "focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
        pressed ? "border-foreground/40 bg-muted text-foreground" : "text-muted-foreground hover:text-foreground",
      )}
    >
      {label}
      {detail && <span className="font-normal text-muted-foreground">· {detail}</span>}
    </Link>
  )
}

function FindingLink({ finding, selected, to, onSelect }: { finding: Finding; selected: boolean; to: string; onSelect: () => void }) {
  return (
    <Link
      to={to}
      onClick={onSelect}
      aria-current={selected ? "true" : undefined}
      className={cn(
        "flex items-center gap-2 rounded-md border px-2.5 py-2 transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
        selected ? "border-foreground/40 bg-muted" : "hover:bg-muted",
      )}
    >
      <StatusBadge status={finding.status} className="w-24 shrink-0 justify-center" />
      <span className="flex min-w-0 flex-col">
        <span className="truncate text-sm">{finding.title}</span>
        <span className="text-xs text-muted-foreground">{categoryLabel(finding.category)}</span>
      </span>
    </Link>
  )
}
