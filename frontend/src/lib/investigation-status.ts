import type { InvestigationStatus } from "@/api/types"

/**
 * Display order, most to least severe, with unknown last because it is not a judgement.
 * Matches STATUS_ORDER in backend/app/investigations/schemas.py.
 */
export const INVESTIGATION_STATUSES: readonly InvestigationStatus[] = ["critical", "warning", "info", "ok", "unknown"]

/** The one vocabulary for investigation statuses. The dashboard keeps its own "Normal" label. */
export const STATUS_COPY: Record<InvestigationStatus, { label: string; description: string }> = {
  critical: { label: "Critical", description: "Needs attention now." },
  warning: { label: "Warning", description: "Worth looking into soon." },
  info: { label: "Info", description: "Worth knowing; not a problem on its own." },
  ok: { label: "OK", description: "Checked and within limits." },
  unknown: {
    label: "Unknown",
    description: "Could not be evaluated because evidence was missing or too sparse. This is not a healthy result.",
  },
}

/**
 * Precedence when combining statuses. Unknown ranks above ok: a set of results that includes
 * anything unevaluated cannot be called healthy.
 */
const AGGREGATION_RANK: Record<InvestigationStatus, number> = {
  critical: 4,
  warning: 3,
  info: 2,
  unknown: 1,
  ok: 0,
}

/**
 * The combined status of several findings:
 * - the most severe of critical, warning and info, if any are present;
 * - otherwise unknown if any finding is unknown (unknown never silently becomes ok);
 * - ok only when every finding is ok;
 * - unknown for no findings at all (nothing was checked).
 *
 * Note: the backend's stored overall_status treats a mix of ok and unknown health findings
 * as "ok" (with the unknown count in status_counts). This helper is stricter by design.
 */
export function worstStatus(statuses: Iterable<InvestigationStatus>): InvestigationStatus {
  let worst: InvestigationStatus | undefined
  for (const status of statuses) {
    if (worst === undefined || AGGREGATION_RANK[status] > AGGREGATION_RANK[worst]) worst = status
  }
  return worst ?? "unknown"
}
