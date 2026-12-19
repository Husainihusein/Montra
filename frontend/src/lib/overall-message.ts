import type { InvestigationResponse } from "@/api/types"
import { healthFindings } from "@/lib/findings"

/** Engines before 1.2.0 stored "ok" even when some health findings were unknown. */
function engineCountsUnknownAsNotOk(version: string): boolean {
  const [major, minor] = version.split(".").map(Number)
  return major > 1 || (major === 1 && minor >= 2)
}

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`
}

/**
 * One plain sentence about the stored overall status, counted from the health findings (the
 * evidence finding is excluded, as in the backend). Unknown never reads as healthy, and an
 * older record's stored status is explained rather than recalculated.
 */
export function overallMessage(investigation: InvestigationResponse): string {
  const health = healthFindings(investigation.findings)
  const count = (status: string) => health.filter((finding) => finding.status === status).length
  const [critical, warning, info, ok, unknown] = ["critical", "warning", "info", "ok", "unknown"].map(count)
  const unevaluated = unknown ? ` ${plural(unknown, "finding")} couldn't be evaluated.` : ""

  switch (investigation.overall_status) {
    case "critical":
    case "warning": {
      const parts = [critical && `${critical} critical`, warning && `${warning} warning`].filter(Boolean).join(" and ")
      return `Needs attention: ${parts} ${critical + warning === 1 ? "finding" : "findings"}.${unevaluated}`
    }
    case "info":
      return `No problems found, but ${plural(info, "finding")} ${info === 1 ? "is" : "are"} worth knowing.${unevaluated}`
    case "unknown":
      return unknown === health.length
        ? `Montra couldn't judge this host's health for this window: none of the ${plural(health.length, "health finding")} could be evaluated.`
        : `Montra can't call this host healthy: ${unknown} of ${plural(health.length, "health finding")} couldn't be evaluated. The others found no problems.`
    case "ok":
      if (unknown > 0 && !engineCountsUnknownAsNotOk(investigation.engine_version)) {
        return (
          `Stored as OK by engine ${investigation.engine_version}, which reported OK even when some findings couldn't be evaluated. ` +
          `Here ${unknown} of ${plural(health.length, "health finding")} couldn't be evaluated; the other ${ok} found no problems.`
        )
      }
      return `No problems found in ${plural(health.length, "health finding")}.`
  }
}
