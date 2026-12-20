import { Clock, KeyRound, Package } from "lucide-react"
import { useId } from "react"

import type { ResolvedCommand } from "@/api/types"
import { fillCommand } from "@/lib/commands"
import { COMMAND_PRESENT_NOTE, ENVIRONMENT_LABELS } from "@/lib/guidance"
import { cn } from "@/lib/utils"

import { CopyButton } from "./copy-button"
import { Prose } from "./prose"

interface CommandCardProps {
  resolved: ResolvedCommand
  /** Why to run it at this point, for this finding. The lesson's purpose is always shown too. */
  why?: string
}

/**
 * A read-only Linux command from a lesson: what it is for, the command (filled with the
 * finding's subject where the backend supplied a safe one), what it needs, and how to read its
 * output. Montra never runs it; the learner may copy it. Every card says its output describes
 * the present, not the investigated window.
 */
export function CommandCard({ resolved, why }: CommandCardProps) {
  const { command } = resolved
  const filled = fillCommand(command, resolved.values)
  const titleId = useId()
  const fromFinding = filled.parts.filter((part) => part.kind === "value" && part.source === "finding")

  return (
    <article aria-labelledby={titleId} className="flex min-w-0 flex-col gap-2 rounded-md border p-3">
      <h4 id={titleId} className="sr-only">
        Command: {filled.text}
      </h4>
      {why && (
        <p className="text-sm">
          <Prose text={why} />
        </p>
      )}
      <p className={cn("text-sm", why && "text-muted-foreground")}>
        <Prose text={command.purpose} />
      </p>

      <div className="flex flex-wrap items-start gap-2">
        <pre className="min-w-0 flex-1 overflow-x-auto rounded-md bg-muted px-3 py-2 font-mono text-xs">
          <code>
            {filled.parts.map((part, index) =>
              part.kind === "value" ? (
                <span
                  key={index}
                  className={part.source === "example" ? "underline decoration-dotted underline-offset-4" : "font-semibold"}
                >
                  {part.text}
                </span>
              ) : (
                part.text
              ),
            )}
          </code>
        </pre>
        <CopyButton text={filled.text} label={`Copy command: ${filled.text}`} />
      </div>

      <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
        {fromFinding.map((part) => (
          <li key={part.text}>
            <code className="font-mono font-semibold text-foreground">{part.text}</code> is named in this finding.
          </li>
        ))}
        {filled.examples.map((example) => (
          <li key={example.placeholder}>
            <code className="font-mono text-foreground">{example.example}</code> is an example: replace it with the{" "}
            {example.noun} you are investigating.
          </li>
        ))}
        {command.needs_root && (
          <li className="flex items-start gap-1.5">
            <KeyRound aria-hidden className="mt-0.5 size-3.5 shrink-0" />
            <span>Needs root: run it as root (for example with sudo) only if you are allowed to.</span>
          </li>
        )}
        {command.package && (
          <li className="flex items-start gap-1.5">
            <Package aria-hidden className="mt-0.5 size-3.5 shrink-0" />
            <span>
              May need installing first: it comes in the <code className="font-mono text-foreground">{command.package}</code>{" "}
              package (Debian and Ubuntu name).
            </span>
          </li>
        )}
        <li className="flex items-start gap-1.5">
          <Clock aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span>{COMMAND_PRESENT_NOTE}</span>
        </li>
      </ul>

      <details className="text-xs">
        <summary className="cursor-pointer font-medium">How to read the output</summary>
        <div className="mt-2 flex flex-col gap-3">
          <figure className="flex flex-col gap-1">
            <figcaption className="text-muted-foreground">Example output, written to illustrate: not from this machine.</figcaption>
            <pre className="overflow-x-auto rounded-md bg-muted px-3 py-2 font-mono">{command.example_output}</pre>
          </figure>
          <div>
            <h5 className="font-medium">What the output shows</h5>
            <dl className="mt-1 flex flex-col gap-1.5">
              {command.output_fields.map((field) => (
                <div key={field.field}>
                  <dt>
                    <code className="font-mono">{field.field}</code>
                  </dt>
                  <dd className="text-muted-foreground">
                    <Prose text={field.meaning} />
                    {field.look_for && (
                      <>
                        {" "}
                        <Prose text={field.look_for} />
                      </>
                    )}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
          <div>
            <h5 className="font-medium">What to look for</h5>
            <ul className="mt-1 list-disc pl-4 text-muted-foreground">
              {command.look_for.map((item) => (
                <li key={item}>
                  <Prose text={item} />
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h5 className="font-medium">What healthy looks like</h5>
            <p className="mt-1 text-muted-foreground">
              <Prose text={command.healthy_looks_like} />
            </p>
          </div>
          {command.environment_notes.length > 0 && (
            <div>
              <h5 className="font-medium">On other systems</h5>
              <ul className="mt-1 flex flex-col gap-1 text-muted-foreground">
                {command.environment_notes.map((note) => (
                  <li key={note.environment + note.note}>
                    <span className="font-medium text-foreground">{ENVIRONMENT_LABELS[note.environment]}:</span>{" "}
                    <Prose text={note.note} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </details>
    </article>
  )
}
