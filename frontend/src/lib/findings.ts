import type { Check, Finding, FindingCategory, InvestigationStatus, Observation } from "@/api/types"
import { worstStatus } from "@/lib/investigation-status"

/** Categories a learner can filter by (the evidence finding has its own panel). */
export const HEALTH_CATEGORIES: readonly { value: Exclude<FindingCategory, "evidence">; label: string }[] = [
  { value: "cpu", label: "CPU" },
  { value: "memory", label: "Memory" },
  { value: "disk", label: "Disk" },
  { value: "network", label: "Network" },
]

export function categoryLabel(category: FindingCategory): string {
  return category === "evidence" ? "Evidence" : (HEALTH_CATEGORIES.find((c) => c.value === category)?.label ?? category)
}

/** The findings about the host: everything except the evidence-coverage finding. */
export function healthFindings(findings: Finding[]): Finding[] {
  return findings.filter((finding) => finding.category !== "evidence")
}

export function evidenceFinding(findings: Finding[]): Finding | undefined {
  return findings.find((finding) => finding.category === "evidence")
}

export interface FindingGroup {
  id: "attention" | "notable" | "unknown" | "healthy"
  title: string
  findings: Finding[]
}

const GROUPS: readonly { id: FindingGroup["id"]; title: string; statuses: InvestigationStatus[] }[] = [
  { id: "attention", title: "Needs attention", statuses: ["critical", "warning"] },
  { id: "notable", title: "Worth knowing", statuses: ["info"] },
  { id: "unknown", title: "Couldn't evaluate", statuses: ["unknown"] },
  { id: "healthy", title: "Healthy", statuses: ["ok"] },
]

/** Findings in display groups, keeping the backend's order (most severe first) within each. */
export function groupFindings(findings: Finding[]): FindingGroup[] {
  return GROUPS.map(({ id, title, statuses }) => ({
    id,
    title,
    findings: findings.filter((finding) => statuses.includes(finding.status)),
  })).filter((group) => group.findings.length > 0)
}

/** The combined status of one category's findings (unknown outranks ok). */
export function categoryStatus(findings: Finding[], category: FindingCategory): InvestigationStatus | undefined {
  const inCategory = findings.filter((finding) => finding.category === category)
  return inCategory.length ? worstStatus(inCategory.map((finding) => finding.status)) : undefined
}

/** What to show first: the first finding needing attention, else the first unknown, else the first. */
export function defaultFinding(findings: Finding[]): Finding | undefined {
  return (
    findings.find((finding) => finding.status === "critical" || finding.status === "warning") ??
    findings.find((finding) => finding.status === "unknown") ??
    findings[0]
  )
}

function formatNumber(value: number): string {
  return Number.isInteger(value) ? value.toLocaleString() : value.toLocaleString(undefined, { maximumFractionDigits: 3 })
}

/**
 * An observation's value as the backend sent it, with its unit. A fraction is shown as a
 * percentage; null is "Not available", never 0. Nothing is estimated or filled in.
 */
export function formatObservation(observation: Pick<Observation, "value" | "unit">): string {
  const { value, unit } = observation
  if (value === null) return "Not available"
  if (typeof value === "string") return value
  if (unit === "fraction") return `${(value * 100).toLocaleString(undefined, { maximumFractionDigits: 1 })}%`
  if (unit === "%") return `${formatNumber(value)}%`
  return unit ? `${formatNumber(value)} ${unit}` : formatNumber(value)
}

/** A check's measured value or threshold exactly as sent (checks carry no unit). */
export function formatCheckNumber(value: number | null): string {
  return value === null ? "Not available" : formatNumber(value)
}

export const OPERATOR_WORDS: Record<NonNullable<Check["operator"]>, string> = {
  ">=": "at least",
  ">": "more than",
  "<=": "at most",
  "<": "less than",
  "==": "equal to",
}

/** Yes / No / Not evaluated: was the check's condition met? (Not whether that is good.) */
export function checkOutcome(check: Check): "yes" | "no" | "not-evaluated" {
  return check.passed === null ? "not-evaluated" : check.passed ? "yes" : "no"
}

/** A data-sufficiency check: "<metric>.sufficient" (enough values to judge that metric?). */
export function isSufficiencyCheck(check: Check): boolean {
  return check.id.endsWith(".sufficient")
}

export interface MissingEvidence {
  /** Metrics whose data was missing or too sparse, with values received and needed. */
  insufficient: { metric: string; received: number | null; needed: number | null; requirement: string }[]
  /** Conditions the rule could not evaluate (passed: null). */
  notEvaluated: Check[]
  /** Observations without a value. */
  unavailable: Observation[]
}

/** Everything a finding could not measure or check, taken directly from its checks and observations. */
export function missingEvidence(finding: Finding): MissingEvidence {
  return {
    insufficient: finding.reasoning
      .filter((check) => isSufficiencyCheck(check) && check.passed === false)
      .map((check) => ({
        metric: check.metric ?? check.id.replace(/\.sufficient$/, ""),
        received: check.value,
        needed: check.threshold,
        requirement: check.description,
      })),
    notEvaluated: finding.reasoning.filter((check) => check.passed === null),
    unavailable: finding.observations.filter((observation) => observation.value === null),
  }
}

export function hasMissingEvidence(missing: MissingEvidence): boolean {
  return missing.insufficient.length + missing.notEvaluated.length + missing.unavailable.length > 0
}
