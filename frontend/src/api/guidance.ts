import { getJson } from "@/api/client"
import type { FindingGuidance } from "@/api/types"

/**
 * GET /api/v1/investigations/{investigationId}/findings/{findingId}/guidance: a stored finding's
 * guidance, addressed by the finding's database id. A 404 means the investigation does not exist
 * or the finding is not one of its findings.
 */
export function getFindingGuidance(investigationId: number, findingId: number, signal?: AbortSignal) {
  const path = `/api/v1/investigations/${encodeURIComponent(String(investigationId))}/findings/${encodeURIComponent(String(findingId))}/guidance`
  return getJson<FindingGuidance>(path, signal)
}
