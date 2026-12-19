import { CircleCheckBig, CircleMinus, CircleSlash } from "lucide-react"

import type { Check } from "@/api/types"
import { checkOutcome, formatCheckNumber, OPERATOR_WORDS } from "@/lib/findings"
import { cn } from "@/lib/utils"

const OUTCOME = {
  yes: { label: "Yes", icon: CircleCheckBig, hint: "condition met" },
  no: { label: "No", icon: CircleMinus, hint: "condition not met" },
  "not-evaluated": { label: "Not evaluated", icon: CircleSlash, hint: "data missing" },
} as const

/**
 * Rule conditions: each check the rule evaluated, answered Yes / No / Not evaluated. Yes only
 * means the condition was met; whether that is a problem depends on the condition, so the
 * outcome is shown in neutral colours, never as good or bad.
 */
export function ReasoningChecks({ checks }: { checks: Check[] }) {
  if (checks.length === 0) {
    return <p className="text-xs text-muted-foreground">This finding recorded no conditions.</p>
  }
  return (
    <ol className="flex flex-col divide-y rounded-md border">
      {checks.map((check) => {
        const outcome = checkOutcome(check)
        const { label, icon: Icon, hint } = OUTCOME[outcome]
        return (
          <li key={check.id} className="flex flex-col gap-1 px-3 py-2 sm:flex-row sm:items-start sm:gap-3">
            <span
              className={cn(
                "inline-flex w-32 shrink-0 items-center gap-1.5 text-xs font-medium",
                outcome === "not-evaluated" && "text-muted-foreground",
              )}
            >
              <Icon aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
              {label}
              <span className="sr-only"> ({hint})</span>
            </span>
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="text-xs">{check.description}</span>
              <span className="text-xs text-muted-foreground tabular-nums">
                {comparison(check)}
              </span>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

/** "Measured 0.42; condition: at least 0.25", or why there was no measurement. */
function comparison(check: Check): string {
  const measured = check.value === null ? "No measured value" : `Measured ${formatCheckNumber(check.value)}`
  if (check.operator === null || check.threshold === null) return measured
  return `${measured}; condition: ${OPERATOR_WORDS[check.operator]} ${formatCheckNumber(check.threshold)}`
}
