import { getJson } from "@/api/client"
import type { Thresholds } from "@/api/types"

/** GET /api/v1/thresholds: the health limits the dashboard and investigations share. */
export function getThresholds(signal?: AbortSignal) {
  return getJson<Thresholds>("/api/v1/thresholds", signal)
}
