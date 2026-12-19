import type { ReactNode } from "react"

import { cn } from "@/lib/utils"

interface PanelProps {
  title: string
  /** Optional right-aligned header content, typically the current value. */
  aside?: ReactNode
  children: ReactNode
  className?: string
}

/**
 * The frame every dashboard panel shares: a hairline border, a compact header and a body.
 * No shadow or gradient. Panels are separated by the grid gap, Grafana-style.
 */
export function Panel({ title, aside, children, className }: PanelProps) {
  return (
    <section
      aria-label={title}
      className={cn("flex min-w-0 flex-col rounded-lg border bg-panel", className)}
    >
      <header className="flex h-10 items-center justify-between gap-3 px-4">
        <h2 className="truncate text-[13px] font-medium">{title}</h2>
        {aside !== undefined && (
          <div className="shrink-0 text-[13px] text-muted-foreground tabular-nums">{aside}</div>
        )}
      </header>
      <div className="min-h-0 flex-1 px-2 pb-3">{children}</div>
    </section>
  )
}
