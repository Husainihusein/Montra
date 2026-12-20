import { Ban, KeyRound, Lightbulb, OctagonAlert, Settings, Timer, type LucideIcon } from "lucide-react"
import { useId, type ReactNode } from "react"

import type { ActionKind, ResolvedAction } from "@/api/types"
import { ACTION_KIND_COPY, NOT_EXECUTED_NOTE } from "@/lib/guidance"
import { cn } from "@/lib/utils"

import { CommandCard } from "./command-card"
import { Prose } from "./prose"

const KIND_ICONS: Record<ActionKind, LucideIcon> = {
  advice: Lightbulb,
  runtime: Timer,
  configuration: Settings,
  disruptive: OctagonAlert,
}

/**
 * One conditional remedy: what kind of change it is, when it fits, what must be true first, what
 * can go wrong, how to undo it and how to tell whether it worked. Montra never runs an action.
 * A runtime or configuration example is shown as text only, with no copy button; a disruptive
 * action has no command at all.
 */
export function ActionCard({ action }: { action: ResolvedAction }) {
  const titleId = useId()
  const kind = ACTION_KIND_COPY[action.kind]
  const Icon = KIND_ICONS[action.kind]

  return (
    <article
      aria-labelledby={titleId}
      className={cn("flex min-w-0 flex-col gap-3 rounded-md border p-3", action.kind === "disruptive" && "border-foreground/40")}
    >
      <header className="flex flex-col gap-1">
        <p className="flex items-center gap-1.5 text-xs font-medium">
          <Icon aria-hidden className="size-3.5 shrink-0" />
          <span>{kind.label}</span>
        </p>
        <h4 id={titleId} className="text-sm font-semibold">
          {action.title}
        </h4>
        <p className="text-xs text-muted-foreground">{kind.description}</p>
      </header>

      <Part title="When this fits">
        <p>
          <Prose text={action.when} />
        </p>
      </Part>
      <Part title="Why it helps">
        <p>
          <Prose text={action.why_it_helps} />
        </p>
      </Part>
      <List title="Before you start" items={action.prerequisites} />
      <List title="Risks" items={action.risks} />
      <List title="Side effects" items={action.side_effects} />

      {action.example_command !== null && (
        <Part title="Example only">
          <p className="text-xs text-muted-foreground">
            Shown to explain the change, not to be copied as it is. There is deliberately no copy button.
          </p>
          <pre className="overflow-x-auto rounded-md border border-dashed px-3 py-2 font-mono text-xs">
            <code>{action.example_command}</code>
          </pre>
          {Object.keys(action.placeholders).length > 0 && (
            <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
              {Object.entries(action.placeholders).map(([name, meaning]) => (
                <li key={name}>
                  <code className="font-mono text-foreground">{`{${name}}`}</code>: {meaning}.
                </li>
              ))}
            </ul>
          )}
        </Part>
      )}
      {action.kind === "disruptive" && (
        <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <Ban aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span>No command is given for this on purpose: how to do it safely depends on the program and the service it belongs to.</span>
        </p>
      )}
      {action.needs_root && (
        <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <KeyRound aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span>Needs root.</span>
        </p>
      )}

      {action.rollback && (
        <Part title="How to undo it">
          <p>
            <Prose text={action.rollback} />
          </p>
        </Part>
      )}
      <Part title="How to check it worked">
        {action.verify.length > 0 && (
          <ul className="list-disc pl-4">
            {action.verify.map((item) => (
              <li key={item}>
                <Prose text={item} />
              </li>
            ))}
          </ul>
        )}
        {action.verify_commands.map((resolved) => (
          <CommandCard key={`${resolved.lesson}/${resolved.command.id}`} resolved={resolved} />
        ))}
      </Part>

      <p className="border-t pt-2 text-xs text-muted-foreground">{NOT_EXECUTED_NOTE}</p>
    </article>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-1 text-sm">
      <h5 className="text-xs font-medium">{title}</h5>
      {children}
    </section>
  )
}

function List({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null
  return (
    <Part title={title}>
      <ul className="list-disc pl-4">
        {items.map((item) => (
          <li key={item}>
            <Prose text={item} />
          </li>
        ))}
      </ul>
    </Part>
  )
}
