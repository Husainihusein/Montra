import { BookOpen, Clock } from "lucide-react"
import type { ReactNode } from "react"
import { Link } from "react-router"

import type { GuidedStages, ResolvedStep } from "@/api/types"
import { StatusBadge } from "@/components/investigations/status-badge"
import type { GuidedFinding } from "@/hooks/use-guidance"
import { fillCommand } from "@/lib/commands"
import { formatRelativeTime } from "@/lib/format"
import { formatWindow } from "@/lib/time-window"

import { ActionCard } from "./action-card"
import { CommandCard } from "./command-card"
import { InterpretationBlock, MeasuredBlock, PossibleCause, ReadingsBlock } from "./explanation"
import { Prose } from "./prose"

/**
 * The content of each guidance stage, rendered from the resolved API response. Only content:
 * which stages exist and whether they are open is decided by FindingDetail.
 */

export function UnderstandContent({ stages }: { stages: GuidedStages }) {
  return (
    <>
      <InterpretationBlock paragraphs={stages.understand.meaning} />
      {stages.understand.measured.length > 0 && <MeasuredBlock values={stages.understand.measured} />}
    </>
  )
}

export interface RelatedFindingLinks {
  href: (ruleId: string) => string
  onSelect: () => void
}

export function LearnContent({ stages, relatedLinks }: { stages: GuidedStages; relatedLinks?: RelatedFindingLinks }) {
  const { focus, terms, lessons, related_findings: related } = stages.learn
  return (
    <>
      <div className="flex max-w-prose flex-col gap-2 text-sm">
        {focus.map((paragraph) => (
          <p key={paragraph}>
            <Prose text={paragraph} />
          </p>
        ))}
      </div>
      {terms.length > 0 && (
        <Part title="Terms">
          <dl className="flex max-w-prose flex-col gap-2 text-sm">
            {terms.map((term) => (
              <div key={term.term}>
                <dt className="font-medium">{term.term}</dt>
                <dd className="text-muted-foreground">
                  <Prose text={term.definition} />
                </dd>
              </div>
            ))}
          </dl>
        </Part>
      )}
      {related.length > 0 && (
        <Part title="Related findings in this investigation">
          <ul className="flex flex-col gap-1.5 text-sm">
            {related.map((finding) => (
              <li key={finding.finding_id} className="flex flex-wrap items-center gap-2">
                <StatusBadge status={finding.status} />
                {/* The evidence finding is shown under Evidence quality, not in the finding list. */}
                {relatedLinks && !finding.rule_id.startsWith("evidence.") ? (
                  <Link to={relatedLinks.href(finding.rule_id)} onClick={relatedLinks.onSelect} className="font-medium underline underline-offset-4">
                    {finding.title}
                  </Link>
                ) : (
                  <span>
                    {finding.title}
                    {finding.rule_id.startsWith("evidence.") && <span className="text-muted-foreground"> (see Evidence quality above)</span>}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Part>
      )}
      <Part title="Read more">
        <ul className="flex flex-col gap-2 text-sm">
          {lessons.map((lesson) => (
            <li key={lesson.key}>
              <Link to={`/learn/${lesson.key}`} className="inline-flex items-center gap-1.5 font-medium underline underline-offset-4">
                <BookOpen aria-hidden className="size-3.5 shrink-0" />
                {lesson.title}
              </Link>
              <p className="text-xs text-muted-foreground">
                <Prose text={lesson.summary} />
              </p>
            </li>
          ))}
        </ul>
      </Part>
    </>
  )
}

/**
 * The investigated window against the present: the measurements and charts come from stored
 * samples of that window, while the commands below show the machine as it is now.
 */
export function HistoryNote({ guidance, now }: { guidance: GuidedFinding; now: number }) {
  return (
    <div role="note" className="flex items-start gap-2 rounded-md bg-muted px-3 py-2 text-xs">
      <Clock aria-hidden className="mt-0.5 size-3.5 shrink-0" />
      <div className="flex flex-col gap-1">
        <p>
          <span className="font-medium">Montra's measurements</span> come from the stored samples of{" "}
          {formatWindow(guidance.window_start, guidance.window_end)} (ended {formatRelativeTime(guidance.window_end, now)}).
        </p>
        <p>
          <span className="font-medium">The commands below:</span> {guidance.current_state_note}
        </p>
      </div>
    </div>
  )
}

export function InvestigateContent({ guidance, now }: { guidance: GuidedFinding; now: number }) {
  return (
    <>
      <HistoryNote guidance={guidance} now={now} />
      <ol className="flex flex-col gap-3">
        {guidance.guidance.investigate.map((step, index) => (
          <li key={step.id} className="flex flex-col gap-1">
            <span className="text-xs font-medium text-muted-foreground">Step {index + 1}</span>
            <CommandCard resolved={step.command} why={step.why} />
          </li>
        ))}
      </ol>
    </>
  )
}

function commandText(step: ResolvedStep) {
  return <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">{fillCommand(step.command.command, step.command.values).text}</code>
}

export function InterpretContent({ stages }: { stages: GuidedStages }) {
  const { hypotheses, limitations } = stages.interpret
  return (
    <>
      {stages.investigate.length > 0 && (
        <Part title="Reading the results">
          <div className="flex flex-col gap-3">
            {stages.investigate.map((step) => (
              <ReadingsBlock key={step.id} command={commandText(step)} readings={step.readings} />
            ))}
          </div>
        </Part>
      )}
      {hypotheses.length > 0 && (
        <Part title="Possible causes">
          <div className="flex flex-col gap-3">
            {hypotheses.map((hypothesis) => (
              <PossibleCause key={hypothesis.statement} hypothesis={hypothesis} />
            ))}
          </div>
        </Part>
      )}
      {limitations.length > 0 && (
        <Part title="What this can't show">
          <ul className="flex max-w-prose list-disc flex-col gap-1 pl-4 text-sm text-muted-foreground">
            {limitations.map((limitation) => (
              <li key={limitation}>
                <Prose text={limitation} />
              </li>
            ))}
          </ul>
        </Part>
      )}
    </>
  )
}

export function ResolveContent({ resolve }: { resolve: NonNullable<GuidedStages["resolve"]> }) {
  return (
    <>
      <p className="max-w-prose text-sm">
        <Prose text={resolve.summary} />
      </p>
      {resolve.actions.map((action) => (
        <ActionCard key={action.id} action={action} />
      ))}
    </>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <h4 className="text-xs font-medium">{title}</h4>
      {children}
    </section>
  )
}
