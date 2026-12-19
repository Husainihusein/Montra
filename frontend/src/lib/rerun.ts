import type { InvestigationRequest, InvestigationResponse } from "@/api/types"

/** The window length in whole minutes, as it was requested (stored windows are whole minutes). */
export function windowMinutes(investigation: Pick<InvestigationResponse, "window_start" | "window_end">): number {
  return Math.round((Date.parse(investigation.window_end) - Date.parse(investigation.window_start)) / 60_000)
}

/** The request that repeats an investigation: same host, scope and length; same end, or now. */
export function rerunRequest(investigation: InvestigationResponse, sameWindow: boolean): InvestigationRequest {
  const request: InvestigationRequest = {
    hostname: investigation.hostname,
    scope: investigation.scope,
    window_minutes: windowMinutes(investigation),
  }
  // Sent exactly as stored, so the same window is investigated again.
  if (sameWindow) request.window_end = investigation.window_end
  return request
}
