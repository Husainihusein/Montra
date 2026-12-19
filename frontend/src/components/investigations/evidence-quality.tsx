import type { EvidenceSummary, Finding } from "@/api/types"
import { StatusBadge } from "@/components/investigations/status-badge"
import { metricLabel } from "@/lib/metric-catalog"
import { formatWindow } from "@/lib/time-window"

interface EvidenceQualityProps {
  summary: EvidenceSummary
  /** The evidence.coverage finding, if the investigation has one. */
  finding: Finding | undefined
}

const NOT_RECORDED = "Not recorded"

/**
 * How complete the data behind this investigation was. It qualifies every finding, so it comes
 * first. Values come from the stored evidence summary and the evidence-coverage finding; a field
 * the summary lacks reads "Not recorded", never 0.
 */
export function EvidenceQuality({ summary, finding }: EvidenceQualityProps) {
  const coverage = summary.sample_coverage
  const gaps = (finding?.evidence_refs ?? []).filter((ref) => ref.kind === "window" && ref.note === "no samples")
  const metricCoverage = Object.entries(summary.metric_coverage ?? {}).sort(([, a], [, b]) => a - b)

  return (
    <section aria-label="Evidence quality" className="flex flex-col gap-3 rounded-lg border bg-panel p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-medium">Evidence quality</h2>
        {finding && <StatusBadge status={finding.status} />}
      </div>
      {finding ? (
        <p className="text-sm">
          <span className="font-medium">{finding.title}.</span> <span className="text-muted-foreground">{finding.summary}</span>
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">This investigation has no evidence-coverage finding.</p>
      )}

      <div className="flex flex-col gap-1">
        <div className="flex items-baseline justify-between text-xs">
          <span id="coverage-label" className="font-medium">Samples received</span>
          <span className="text-muted-foreground tabular-nums">
            {summary.samples ?? NOT_RECORDED} of {summary.expected_samples ?? NOT_RECORDED} expected
            {coverage !== undefined && ` (${percent(coverage)})`}
          </span>
        </div>
        {coverage !== undefined && (
          <div
            role="meter"
            aria-labelledby="coverage-label"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(Math.min(coverage, 1) * 100)}
            aria-valuetext={percent(coverage)}
            className="h-1.5 overflow-hidden rounded-full bg-muted"
          >
            <div className="h-full rounded-full bg-foreground/60" style={{ width: `${Math.min(coverage, 1) * 100}%` }} />
          </div>
        )}
      </div>

      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs sm:grid-cols-4">
        <Item label="Expected interval" value={seconds(summary.expected_interval_seconds)} />
        <Item label="Observed median interval" value={seconds(summary.observed_median_interval_seconds)} />
        <Item label="Reporting gaps" value={summary.gap_count ?? NOT_RECORDED} />
        <Item label="Largest gap" value={seconds(summary.largest_gap_seconds)} />
      </dl>

      {gaps.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="text-xs font-medium">
            {summary.gap_count !== undefined && summary.gap_count > gaps.length
              ? `The ${gaps.length} longest of ${summary.gap_count} gaps`
              : "Gaps without samples"}
          </h3>
          <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground">
            {gaps.map((gap, index) => (
              <li key={index} className="tabular-nums">
                {gap.start && gap.end ? formatWindow(gap.start, gap.end) : NOT_RECORDED}
                {gap.value !== null && ` (${gap.value} s)`}
              </li>
            ))}
          </ul>
        </div>
      )}

      {metricCoverage.length > 0 && (
        <details className="text-xs">
          <summary className="cursor-pointer font-medium">Coverage per metric ({metricCoverage.length})</summary>
          <table className="mt-2 w-full">
            <thead className="text-left text-muted-foreground">
              <tr>
                <th scope="col" className="py-1 font-medium">Metric</th>
                <th scope="col" className="py-1 text-right font-medium">Samples with a value</th>
              </tr>
            </thead>
            <tbody>
              {metricCoverage.map(([metric, share]) => (
                <tr key={metric} className="border-t">
                  <th scope="row" className="py-1 text-left font-normal">
                    {metricLabel(metric)} <code className="font-mono text-muted-foreground">({metric})</code>
                  </th>
                  <td className="py-1 text-right tabular-nums">{percent(share)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  )
}

function Item({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  )
}

function percent(fraction: number): string {
  return `${(fraction * 100).toLocaleString(undefined, { maximumFractionDigits: 1 })}%`
}

function seconds(value: number | null | undefined): string {
  if (value === undefined) return NOT_RECORDED
  if (value === null) return "None"
  return `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })} s`
}
