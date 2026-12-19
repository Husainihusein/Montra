import type { Observation } from "@/api/types"
import { formatObservation } from "@/lib/findings"

const AGGREGATION_WORDS: Record<Observation["aggregation"], string> = {
  latest: "latest value",
  mean: "average",
  p95: "95th percentile",
  max: "peak",
  min: "lowest",
  fraction: "share of samples",
  total: "total",
  rate: "rate",
  count: "count",
  value: "value",
  correlation: "correlation",
}

/** Measurements: values computed from the stored samples, exactly as the backend reported them. */
export function ObservationsTable({ observations }: { observations: Observation[] }) {
  if (observations.length === 0) {
    return <p className="text-xs text-muted-foreground">This finding reported no measurements.</p>
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs">
        <thead className="text-left text-muted-foreground">
          <tr className="border-b">
            <th scope="col" className="py-1.5 pr-3 font-medium">Measurement</th>
            <th scope="col" className="py-1.5 pr-3 font-medium">How</th>
            <th scope="col" className="py-1.5 text-right font-medium">Value</th>
          </tr>
        </thead>
        <tbody>
          {observations.map((observation) => (
            <tr key={observation.key} className="border-b last:border-0">
              <th scope="row" className="py-1.5 pr-3 text-left font-normal">{observation.label}</th>
              <td className="py-1.5 pr-3 text-muted-foreground">{AGGREGATION_WORDS[observation.aggregation]}</td>
              <td className={observation.value === null ? "py-1.5 text-right text-muted-foreground italic" : "py-1.5 text-right tabular-nums"}>
                {formatObservation(observation)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
