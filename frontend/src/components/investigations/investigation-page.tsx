import { ArrowLeft, CircleAlert, SearchX, Unplug } from "lucide-react"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { Link, useParams, useSearchParams } from "react-router"

import { isNotFound } from "@/api/client"
import { isUnreachable } from "@/api/investigations"
import type { FindingCategory, InvestigationResponse } from "@/api/types"
import { EvidenceCharts } from "@/components/investigations/charts/evidence-charts"
import { EvidenceQuality } from "@/components/investigations/evidence-quality"
import { FindingDetail } from "@/components/investigations/finding-detail"
import { FindingList } from "@/components/investigations/finding-list"
import { InvestigationHeader } from "@/components/investigations/investigation-header"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useGuidanceState } from "@/hooks/use-guidance"
import { useInvestigation } from "@/hooks/use-investigations"
import { parseChartRange, rangeSearch } from "@/lib/evidence-charts"
import { defaultFinding, evidenceFinding, HEALTH_CATEGORIES, healthFindings } from "@/lib/findings"

/** A positive whole number from the URL, or undefined (then nothing is requested). */
function parseId(value: string | undefined): number | undefined {
  if (!value || !/^\d+$/.test(value)) return undefined
  const id = Number(value)
  return Number.isSafeInteger(id) && id > 0 ? id : undefined
}

const CATEGORIES = new Set<string>(HEALTH_CATEGORIES.map((category) => category.value))

/** /investigations/:id — one stored investigation, with ?finding=, ?category= and ?range= in the URL. */
export function InvestigationPage() {
  const id = parseId(useParams().id)
  const query = useInvestigation(id)

  if (id === undefined || isNotFound(query.error)) {
    return (
      <Frame>
        <Notice icon={<SearchX className="size-6" />} title="Investigation not found" role="status">
          <p>There is no stored investigation at this address.</p>
        </Notice>
      </Frame>
    )
  }
  if (query.isPending) {
    return (
      <Frame>
        <div aria-busy="true" aria-label="Loading investigation" className="flex flex-col gap-3">
          <Skeleton className="h-40 rounded-lg" />
          <Skeleton className="h-32 rounded-lg" />
          <div className="grid gap-3 lg:grid-cols-[minmax(300px,380px)_1fr]">
            <Skeleton className="h-80 rounded-lg" />
            <Skeleton className="h-80 rounded-lg" />
          </div>
        </div>
      </Frame>
    )
  }
  if (query.isError) {
    const unreachable = isUnreachable(query.error)
    return (
      <Frame>
        <Notice
          icon={unreachable ? <Unplug className="size-6" /> : <CircleAlert className="size-6" />}
          title={unreachable ? "Backend unreachable" : "Couldn't load the investigation"}
          role="alert"
        >
          <p>{unreachable ? "Montra can't reach its backend. Check that it is running on port 8000." : query.error.message}</p>
          <Button variant="outline" size="xs" className="mt-3" onClick={() => void query.refetch()} disabled={query.isFetching}>
            {query.isFetching ? "Retrying…" : "Try again"}
          </Button>
        </Notice>
      </Frame>
    )
  }
  return (
    <Frame>
      <InvestigationView investigation={query.data} />
    </Frame>
  )
}

function InvestigationView({ investigation }: { investigation: InvestigationResponse }) {
  const [params] = useSearchParams()
  const findings = healthFindings(investigation.findings)
  const categoryParam = params.get("category")
  const category = categoryParam && CATEGORIES.has(categoryParam) ? (categoryParam as FindingCategory) : undefined
  const visible = category ? findings.filter((finding) => finding.category === category) : findings
  const selected = visible.find((finding) => finding.rule_id === params.get("finding")) ?? defaultFinding(visible)
  // Captured once, so chart windows (and their cache keys) don't move while the page is open.
  const [loadTimeMs] = useState(() => Date.now())
  // Requested by the finding's database id, not its rule id.
  const guidance = useGuidanceState(investigation.id, selected?.id)

  // Move focus to the detail only after the user picks a finding (not on first load).
  const headingRef = useRef<HTMLHeadingElement>(null)
  const userSelected = useRef(false)
  useEffect(() => {
    if (userSelected.current) {
      headingRef.current?.focus()
      userSelected.current = false
    }
  }, [selected?.rule_id])

  // Finding and category links build a fresh query string, so they also clear ?range=: each
  // finding opens on its own investigation window.
  function hrefFor({ finding, category: next }: { finding?: string; category?: FindingCategory }) {
    const search = new URLSearchParams()
    if (next) search.set("category", next)
    if (finding) search.set("finding", finding)
    const text = search.toString()
    return text ? `?${text}` : "."
  }

  return (
    <>
      <InvestigationHeader investigation={investigation} />
      <EvidenceQuality summary={investigation.evidence_summary} finding={evidenceFinding(investigation.findings)} />
      {findings.length === 0 ? (
        <p className="rounded-lg border bg-panel p-4 text-sm text-muted-foreground">
          This investigation has no health findings, so there is nothing to show beyond the evidence above.
        </p>
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-3 lg:grid-cols-[minmax(300px,380px)_minmax(0,1fr)]">
          <section aria-label="Findings" className="flex min-w-0 flex-col gap-3 rounded-lg border bg-panel p-4">
            <h2 className="text-sm font-medium">Findings</h2>
            <FindingList
              findings={findings}
              category={category}
              selectedId={selected?.rule_id}
              hrefFor={hrefFor}
              onSelect={() => (userSelected.current = true)}
            />
          </section>
          {selected && (
            <FindingDetail
              key={selected.rule_id}
              finding={selected}
              headingRef={headingRef}
              charts={
                <EvidenceCharts
                  investigation={investigation}
                  finding={selected}
                  range={parseChartRange(params.get("range"), selected)}
                  rangeHref={(range) => rangeSearch(params, range)}
                  loadTimeMs={loadTimeMs}
                />
              }
              guidance={guidance}
              relatedLinks={{
                href: (ruleId) => hrefFor({ finding: ruleId }),
                onSelect: () => (userSelected.current = true),
              }}
              now={loadTimeMs}
            />
          )}
        </div>
      )}
    </>
  )
}

function Frame({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex max-w-[1600px] flex-col gap-3 px-4 py-4 sm:px-6">
      <Link
        to="/investigations"
        className="inline-flex w-fit items-center gap-1.5 rounded-sm text-xs text-muted-foreground hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
      >
        <ArrowLeft aria-hidden className="size-3.5" />
        All investigations
      </Link>
      {children}
    </main>
  )
}

function Notice({ icon, title, role, children }: { icon: ReactNode; title: string; role: "status" | "alert"; children: ReactNode }) {
  return (
    <div role={role} className="flex flex-col items-center gap-3 rounded-lg border bg-panel px-6 py-16 text-center">
      <div aria-hidden className="text-muted-foreground">{icon}</div>
      <h1 className="text-sm font-medium">{title}</h1>
      <div className="flex max-w-md flex-col items-center text-sm text-muted-foreground">{children}</div>
    </div>
  )
}
