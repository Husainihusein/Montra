import { ChevronDown } from "lucide-react"
import { useId, type ReactNode } from "react"

import { cn } from "@/lib/utils"

interface GuidedStageProps {
  title: string
  question: string
  open: boolean
  onToggle: () => void
  children: ReactNode
}

/**
 * One collapsible stage of a finding (Understand, Learn, …). A heading with a disclosure
 * button; the content is only rendered while open, so a collapsed stage costs nothing.
 */
export function GuidedStage({ title, question, open, onToggle, children }: GuidedStageProps) {
  const panelId = useId()
  return (
    <section aria-label={title} className="rounded-md border">
      <h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={onToggle}
          className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
        >
          <span className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2">
            <span className="text-sm font-medium">{title}</span>
            <span className="text-xs text-muted-foreground">{question}</span>
          </span>
          <ChevronDown aria-hidden className={cn("size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
        </button>
      </h3>
      <div id={panelId} hidden={!open} className="flex flex-col gap-4 border-t px-3 py-3">
        {open && children}
      </div>
    </section>
  )
}
