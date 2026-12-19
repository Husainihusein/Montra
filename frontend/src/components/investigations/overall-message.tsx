import type { InvestigationResponse } from "@/api/types"
import { overallMessage } from "@/lib/overall-message"

export function OverallMessage({ investigation }: { investigation: InvestigationResponse }) {
  return <p className="text-sm">{overallMessage(investigation)}</p>
}
