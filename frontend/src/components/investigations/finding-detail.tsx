import { BookOpen } from "lucide-react"
import { useState, type ReactNode, type Ref } from "react"
import { Link } from "react-router"

import type { Finding } from "@/api/types"
import { GuidedStage } from "@/components/guidance/guided-stage"
import { GuidanceError, GuidanceSkeleton, GuidanceUnavailable } from "@/components/guidance/guidance-states"
import {
  InterpretContent,
  InvestigateContent,
  LearnContent,
  ResolveContent,
  UnderstandContent,
  type RelatedFindingLinks,
} from "@/components/guidance/stage-content"
import { EvidenceReferences, EvidenceSubjects } from "@/components/investigations/evidence-references"
import { ObservationsTable } from "@/components/investigations/observations-table"
import { ReasoningChecks } from "@/components/investigations/reasoning-checks"
import { StatusBadge } from "@/components/investigations/status-badge"
import { UnavailableEvidence } from "@/components/investigations/unavailable-evidence"
import { Button } from "@/components/ui/button"
import type { GuidanceState } from "@/hooks/use-guidance"
import { categoryLabel, hasMissingEvidence, missingEvidence } from "@/lib/findings"
import { hasInterpretation, showsResolve } from "@/lib/guidance"
import { readGuidancePreferences, saveExpandAll, saveTechnicalOpen } from "@/lib/guidance-preferences"

const CORRELATION_NOTE =
  "A correlation shows that two measurements rose and fell together in this window. It does not show that one caused the other."

type StageId = "understand" | "learn" | "investigate" | "interpret" | "resolve" | "technical"

interface FindingDetailProps {
  finding: Finding
  /** Receives focus when the user selects a finding, so keyboard and mobile users land here. */
  headingRef?: Ref<HTMLHeadingElement>
  /** The finding's measurements over time (EvidenceCharts), shown in Understand. */
  charts?: ReactNode
  /** The finding's guidance, loaded by the page. Without it only Understand and the evidence show. */
  guidance?: GuidanceState
  /** Links from Learn to related findings of the same investigation. */
  relatedLinks?: RelatedFindingLinks
  /** The time the page was loaded, for "ended 3h ago" (fixed, so it doesn't move while reading). */
  now?: number
}

/** Which stages start open: Understand, or everything if the reader chose "Expand all"; technical
 * evidence also when the reader left it open before. */
function initialStages(): Record<StageId, boolean> {
  const { expandAll, technicalOpen } = readGuidancePreferences()
  return {
    understand: true,
    learn: expandAll,
    investigate: expandAll,
    interpret: expandAll,
    resolve: expandAll,
    technical: expandAll || technicalOpen,
  }
}

/**
 * One finding, as guided stages. The conclusion (status and the engine's summary) is always
 * visible; then Understand (open), Learn, Investigate, Interpret and Resolve (from the guidance
 * API), and the complete technical evidence. The engine's result is never changed: guidance only
 * explains it. Charts and guidance are passed in by the page, so this component stays
 * presentational.
 */
export function FindingDetail({ finding, headingRef, charts, guidance, relatedLinks, now }: FindingDetailProps) {
  const [open, setOpen] = useState(initialStages)
  const [shownAt] = useState(() => Date.now())
  const involvesCorrelation =
    finding.observations.some((observation) => observation.aggregation === "correlation") ||
    finding.reasoning.some((check) => check.id.startsWith("correlation."))
  const unknown = finding.status === "unknown"
  const showUnavailable = !unknown && hasMissingEvidence(missingEvidence(finding))

  const guided = guidance?.kind === "guided" ? guidance.guidance : undefined
  const stages = guided?.guidance
  const present: StageId[] = [
    "understand",
    ...(stages ? (["learn"] as const) : []),
    ...(stages && stages.investigate.length > 0 ? (["investigate"] as const) : []),
    ...(stages && hasInterpretation(stages) ? (["interpret"] as const) : []),
    ...(stages && showsResolve(finding.status, stages.resolve) ? (["resolve"] as const) : []),
    "technical",
  ]
  const allOpen = present.every((stage) => open[stage])

  function toggle(stage: StageId) {
    const next = !open[stage]
    setOpen({ ...open, [stage]: next })
    if (stage === "technical") saveTechnicalOpen(next)
  }

  function setAll(value: boolean) {
    setOpen({ understand: value, learn: value, investigate: value, interpret: value, resolve: value, technical: value })
    saveExpandAll(value)
    if (!value) saveTechnicalOpen(false)
  }

  const stage = (id: StageId, title: string, question: string, children: ReactNode) => (
    <GuidedStage title={title} question={question} open={open[id]} onToggle={() => toggle(id)}>
      {children}
    </GuidedStage>
  )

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

      <Section title="Conclusion" caption="What Montra concluded from the stored measurements in this window.">
        <StatusBadge status={finding.status} showDescription />
        <p className="text-sm">{finding.summary}</p>
      </Section>

      <div className="flex flex-col gap-2">
        <div className="flex justify-end">
          <Button type="button" variant="ghost" size="xs" onClick={() => setAll(!allOpen)}>
            {allOpen ? "Collapse all" : "Expand all"}
          </Button>
        </div>

        {stage(
          "understand",
          "Understand",
          "What happened?",
          <>
            {guidance?.kind === "loading" && <GuidanceSkeleton />}
            {guidance?.kind === "error" && <GuidanceError notFound={guidance.notFound} onRetry={guidance.retry} />}
            {guidance?.kind === "fallback" && <GuidanceUnavailable guidance={guidance.guidance} />}
            {stages && <UnderstandContent stages={stages} />}
            {unknown && (
              <Section nested title="Why this couldn't be evaluated" caption="What Montra could not measure or check in this window.">
                <UnavailableEvidence finding={finding} />
              </Section>
            )}
            {charts && (
              <Section
                nested
                title="How the measurements changed"
                caption="The stored measurements of this investigation's window. Gaps and missing values are shown as they are, never filled in."
              >
                {charts}
              </Section>
            )}
          </>,
        )}

        {stages && stage("learn", "Learn", "What does this mean technically?", <LearnContent stages={stages} relatedLinks={relatedLinks} />)}
        {guided &&
          present.includes("investigate") &&
          stage(
            "investigate",
            "Investigate",
            unknown ? "How can I check the evidence collection?" : "How can I check it myself?",
            <InvestigateContent guidance={guided} now={now ?? shownAt} />,
          )}
        {stages && present.includes("interpret") && stage("interpret", "Interpret", "What could the results mean?", <InterpretContent stages={stages} />)}
        {stages?.resolve &&
          present.includes("resolve") &&
          stage(
            "resolve",
            "Resolve",
            unknown ? "How do I get the missing evidence?" : "What can I do about it?",
            <ResolveContent resolve={stages.resolve} />,
          )}

        {stage(
          "technical",
          "Technical evidence",
          "Every measurement, check and source behind this finding",
          <>
            <Section nested title="What Montra measured" caption="Values computed from the stored samples in this window.">
              <ObservationsTable observations={finding.observations} />
              {involvesCorrelation && <p className="text-xs text-muted-foreground">{CORRELATION_NOTE}</p>}
            </Section>
            <Section
              nested
              title="How Montra decided"
              caption="The conditions the rule checked. Yes means the condition was met, which is not necessarily good or bad: it depends on the condition."
            >
              <ReasoningChecks checks={finding.reasoning} />
            </Section>
            {showUnavailable && (
              <Section nested title="Unavailable evidence" caption="What Montra could not measure or check in this window.">
                <UnavailableEvidence finding={finding} />
              </Section>
            )}
            <Section nested title="Where the evidence comes from" caption="The stored data this finding is based on.">
              <EvidenceReferences refs={finding.evidence_refs} />
            </Section>
          </>,
        )}
      </div>

      <p className="text-xs">
        <Link to={`/learn/${finding.lesson_key}`} className="inline-flex items-center gap-1.5 font-medium underline underline-offset-4">
          <BookOpen aria-hidden className="size-3.5" />
          Learn about this
        </Link>
      </p>
    </article>
  )
}

/** A titled part of the finding. Inside a stage (nested) its heading sits below the stage's. */
function Section({ title, caption, nested = false, children }: { title: string; caption: string; nested?: boolean; children: ReactNode }) {
  const Heading = nested ? "h4" : "h3"
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <div>
        <Heading className="text-sm font-medium">{title}</Heading>
        <p className="text-xs text-muted-foreground">{caption}</p>
      </div>
      {children}
    </section>
  )
}
