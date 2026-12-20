import { Link } from "react-router"

import type { ChartRange } from "@/lib/evidence-charts"

export interface RangeOption {
  range: ChartRange
  label: string
}

/**
 * The time ranges a finding's charts can show, as links: each choice is a URL (?range=), so it
 * can be shared, and Back returns to the previous range, as finding and category choices do.
 */
export function ChartRangeControl({
  options,
  current,
  hrefFor,
}: {
  options: RangeOption[]
  current: ChartRange
  hrefFor: (range: ChartRange) => string
}) {
  return (
    <nav aria-label="Time range" className="flex flex-wrap gap-1.5">
      {options.map(({ range, label }) => {
        const selected = range === current
        return (
          <Link
            key={range}
            to={hrefFor(range)}
            aria-current={selected ? "true" : undefined}
            className={
              "rounded-md border px-2 py-0.5 text-xs transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none " +
              (selected ? "border-foreground/40 bg-accent font-medium text-foreground" : "text-muted-foreground hover:bg-accent hover:text-foreground")
            }
          >
            {label}
          </Link>
        )
      })}
    </nav>
  )
}
