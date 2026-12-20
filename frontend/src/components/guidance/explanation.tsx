import { CircleHelp, Gauge, Lightbulb, type LucideIcon } from "lucide-react"
import type { ReactNode } from "react"

import type { Hypothesis, MeasuredValue, Reading } from "@/api/types"
import { formatObservation } from "@/lib/findings"

import { Prose } from "./prose"

/**
 * Three kinds of statement, always labelled so they can't be mistaken for one another:
 * - Measured: values from the finding's stored observations, as the API returned them;
 * - Interpretation: what those measurements mean;
 * - Possible cause: a hypothesis, never a conclusion, with how to confirm or rule it out.
 * Each label is an icon and words, never colour alone.
 */
const KINDS = {
  measured: { label: "Measured", note: "From this finding's stored measurements.", icon: Gauge },
  interpretation: { label: "Interpretation", note: "What the measurements mean.", icon: Lightbulb },
  cause: { label: "Possible cause", note: "Not confirmed: check it before acting on it.", icon: CircleHelp },
} satisfies Record<string, { label: string; note: string; icon: LucideIcon }>

function Block({ kind, note: noteOverride, children }: { kind: keyof typeof KINDS; note?: string; children: ReactNode }) {
  const { label, note: defaultNote, icon: Icon } = KINDS[kind]
  const note = noteOverride ?? defaultNote
  return (
    <section aria-label={label} className="flex min-w-0 flex-col gap-1.5 rounded-md border-l-2 border-l-foreground/30 py-1 pl-3">
      <p className="flex flex-wrap items-baseline gap-x-2 text-xs">
        <span className="inline-flex items-center gap-1 font-medium">
          <Icon aria-hidden className="size-3.5 shrink-0 self-center" />
          {label}
        </span>
        <span className="text-muted-foreground">{note}</span>
      </p>
      {children}
    </section>
  )
}

export function MeasuredBlock({ values }: { values: MeasuredValue[] }) {
  return (
    <Block kind="measured">
      {values.length === 0 ? (
        <p className="text-sm text-muted-foreground">No measurements to show.</p>
      ) : (
        <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1 text-sm">
          {values.map((value) => (
            <div key={value.key} className="contents">
              <dt className="min-w-0">{value.label}</dt>
              <dd className={value.value === null ? "text-right text-muted-foreground italic" : "text-right tabular-nums"}>
                {formatObservation(value)}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </Block>
  )
}

export function InterpretationBlock({ paragraphs }: { paragraphs: string[] }) {
  return (
    <Block kind="interpretation">
      {paragraphs.map((paragraph) => (
        <p key={paragraph} className="text-sm">
          <Prose text={paragraph} />
        </p>
      ))}
    </Block>
  )
}

export function PossibleCause({ hypothesis }: { hypothesis: Hypothesis }) {
  return (
    <Block kind="cause">
      <p className="text-sm">
        <Prose text={hypothesis.statement} />
      </p>
      <div className="grid gap-2 text-sm sm:grid-cols-2">
        <Checks title="How to confirm it" items={hypothesis.confirm} />
        <Checks title="How to rule it out" items={hypothesis.rule_out} />
      </div>
    </Block>
  )
}

function Checks({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="min-w-0">
      <h5 className="text-xs font-medium">{title}</h5>
      <ul className="list-disc pl-4 text-muted-foreground">
        {items.map((item) => (
          <li key={item}>
            <Prose text={item} />
          </li>
        ))}
      </ul>
    </div>
  )
}

/**
 * How to read one command's output: possible results and what each could mean. Labelled as
 * interpretation, and worded as possibilities, never as conclusions.
 */
export function ReadingsBlock({ command, readings }: { command: ReactNode; readings: Reading[] }) {
  return (
    <Block kind="interpretation" note="What a result could mean, not a conclusion.">
      <p className="text-sm">When you run {command}:</p>
      <ul className="flex flex-col gap-2 text-sm">
        {readings.map((reading) => (
          <li key={reading.if_you_see} className="flex flex-col gap-0.5">
            <span>
              <span className="font-medium">If you see </span>
              <Prose text={reading.if_you_see} />
            </span>
            <span className="text-muted-foreground">
              It could mean: <Prose text={reading.it_could_mean} />
            </span>
            {reading.next && (
              <span className="text-muted-foreground">
                Next: <Prose text={reading.next} />
              </span>
            )}
          </li>
        ))}
      </ul>
    </Block>
  )
}
