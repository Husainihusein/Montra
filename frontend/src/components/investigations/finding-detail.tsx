import { BookOpen } from "lucide-react"
import type { ReactNode, Ref } from "react"
import { Link } from "react-router"

import type { Finding } from "@/api/types"
import { EvidenceReferences, EvidenceSubjects } from "@/components/investigations/evidence-references"
import { ObservationsTable } from "@/components/investigations/observations-table"
import { ReasoningChecks } from "@/components/investigations/reasoning-checks"
import { StatusBadge } from "@/components/investigations/status-badge"
import { UnavailableEvidence } from "@/components/investigations/unavailable-evidence"
import { categoryLabel, hasMissingEvidence, missingEvidence } from "@/lib/findings"

const CORRELATION_NOTE =
  "A correlation shows that two measurements rose and fell together in this window. It does not show that one caused the other."

interface FindingDetailProps {
  finding: Finding
  /** Receives focus when the user selects a finding, so keyboard and mobile users land here. */
  headingRef?: Ref<HTMLHeadingElement>
  /** The finding's measurements over time (EvidenceCharts), shown after the measured values. */
  charts?: ReactNode
}

/**
 * One finding, in clearly separate parts: the conclusion, the measurements, how they changed
 * over time, the rule's conditions, any unavailable evidence, and where the evidence comes from.
 * Everything else shown comes from the finding itself; the charts, which fetch stored metrics,
 * are passed in by the page so this component stays presentational.
 */
export function FindingDetail({ finding, headingRef, charts }: FindingDetailProps) {
  const involvesCorrelation =
    finding.observations.some((observation) => observation.aggregation === "correlation") ||
    finding.reasoning.some((check) => check.id.startsWith("correlation."))
  const showUnavailable = finding.status === "unknown" || hasMissingEvidence(missingEvidence(finding))

  return (
    <article aria-labelledby={`finding-${finding.rule_id}`} className="flex min-w-0 flex-col gap-4 rounded-lg border bg-panel p-4">
      <header className="flex flex-col gap-2">
        <p className="text-xs text-muted-foreground">
          {categoryLabel(finding.category)} · <code className="font-mono">{finding.rule_id}</code> v{finding.rule_version}
        </p>
        <h2 id={`finding-${finding.rule_id}`} ref={headingRef} tabIndex={-1} className="text-base font-semibold tracking-tight outline-none">
          {finding.title}
        </h2>
        <EvidenceSubjects refs={finding.evidence_refs} />
      </header>

      <Section title="Conclusion" caption="What Montra concluded from the measurements and conditions below.">
        <StatusBadge status={finding.status} showDescription />
        <p className="text-sm">{finding.summary}</p>
      </Section>

      <Section title="What Montra measured" caption="Values computed from the stored samples in this window.">
        <ObservationsTable observations={finding.observations} />
        {involvesCorrelation && <p className="text-xs text-muted-foreground">{CORRELATION_NOTE}</p>}
      </Section>

      {charts && (
        <Section
          title="How the measurements changed"
          caption="The stored measurements over time. Gaps and missing values are shown as they are, never filled in."
        >
          {charts}
        </Section>
      )}

      <Section
        title="How Montra decided"
        caption="The conditions the rule checked. Yes means the condition was met, which is not necessarily good or bad: it depends on the condition."
      >
        <ReasoningChecks checks={finding.reasoning} />
      </Section>

      {showUnavailable && (
        <Section
          title={finding.status === "unknown" ? "Why this couldn't be evaluated" : "Unavailable evidence"}
          caption="What Montra could not measure or check in this window."
        >
          <UnavailableEvidence finding={finding} />
        </Section>
      )}

      <Section title="Where the evidence comes from" caption="The stored data this finding is based on.">
        <EvidenceReferences refs={finding.evidence_refs} />
      </Section>

      <p className="text-xs">
        <Link to={`/learn/${finding.lesson_key}`} className="inline-flex items-center gap-1.5 font-medium underline underline-offset-4">
          <BookOpen aria-hidden className="size-3.5" />
          Learn about this
        </Link>
      </p>
    </article>
  )
}

function Section({ title, caption, children }: { title: string; caption: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <div>
        <h3 className="text-sm font-medium">{title}</h3>
        <p className="text-xs text-muted-foreground">{caption}</p>
      </div>
      {children}
    </section>
  )
}
