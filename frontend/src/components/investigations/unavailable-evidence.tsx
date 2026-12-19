import { CircleHelp } from "lucide-react"
import { Link } from "react-router"

import type { Finding } from "@/api/types"
import { formatCheckNumber, hasMissingEvidence, missingEvidence } from "@/lib/findings"
import { metricLabel } from "@/lib/metric-catalog"

/**
 * Unavailable evidence: the specific metrics, conditions and measurements a finding could not
 * use, taken from its checks and observations. For an unknown finding this is the explanation
 * of why it could not be evaluated; for others it shows what the conclusion did not include.
 * Returns nothing when nothing was missing (and the finding is not unknown).
 */
export function UnavailableEvidence({ finding }: { finding: Finding }) {
  const missing = missingEvidence(finding)
  const unknown = finding.status === "unknown"
  if (!unknown && !hasMissingEvidence(missing)) return null

  return (
    <div className="flex flex-col gap-2">
      {unknown && (
        <p className="flex gap-2 text-xs">
          <CircleHelp aria-hidden className="mt-px size-4 shrink-0 text-status-unknown" />
          <span>
            <span className="font-medium">Montra could not evaluate this, so the result is Unknown.</span>{" "}
            <span className="text-muted-foreground">This is not a healthy result: it means the evidence below was missing.</span>
          </span>
        </p>
      )}
      {!unknown && (
        <p className="text-xs text-muted-foreground">
          The conclusion above was reached without the following, so it does not cover them.
        </p>
      )}

      {missing.insufficient.length > 0 && (
        <div className="flex flex-col gap-1">
          <h4 className="text-xs font-medium">Not enough data</h4>
          <ul className="flex flex-col gap-1 text-xs">
            {missing.insufficient.map((item) => (
              <li key={item.metric} className="text-muted-foreground">
                <span className="text-foreground">{metricLabel(item.metric)}</span>{" "}
                <code className="font-mono">({item.metric})</code>: {formatCheckNumber(item.received)} values received,{" "}
                {formatCheckNumber(item.needed)} needed. <span className="italic">Requirement: {item.requirement}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {missing.notEvaluated.length > 0 && (
        <div className="flex flex-col gap-1">
          <h4 className="text-xs font-medium">Conditions not evaluated</h4>
          <ul className="flex flex-col gap-1 text-xs">
            {missing.notEvaluated.map((check) => (
              <li key={check.id} className="text-muted-foreground">
                <span className="text-foreground">{check.description}</span>
                {check.metric && (
                  <>
                    {" "}(needs <code className="font-mono">{check.metric}</code>)
                  </>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {missing.unavailable.length > 0 && (
        <div className="flex flex-col gap-1">
          <h4 className="text-xs font-medium">Measurements not available</h4>
          <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
            {missing.unavailable.map((observation) => (
              <li key={observation.key}>{observation.label}</li>
            ))}
          </ul>
        </div>
      )}

      {unknown && !hasMissingEvidence(missing) && (
        <p className="text-xs text-muted-foreground">
          No specific missing metric or condition was recorded for this finding; its summary above gives the reason.
        </p>
      )}

      {unknown && (
        <p className="text-xs text-muted-foreground">
          <Link to="/learn/evidence-coverage" className="font-medium text-foreground underline underline-offset-4">
            How Montra decides it has enough data
          </Link>
        </p>
      )}
    </div>
  )
}
