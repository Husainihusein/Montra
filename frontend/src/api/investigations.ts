import { NetworkError, getJson, postJson } from "@/api/client"
import type { InvestigationRequest, InvestigationResponse, InvestigationSummary } from "@/api/types"

const BASE = "/api/v1/investigations"

/** POST /api/v1/investigations: run an investigation now and store it. Not idempotent. */
export function createInvestigation(request: InvestigationRequest, signal?: AbortSignal) {
  return postJson<InvestigationResponse>(BASE, request, signal)
}

/** GET /api/v1/investigations: recent investigations, newest first, without findings. */
export function listInvestigations(
  { hostname, limit }: { hostname?: string; limit?: number } = {},
  signal?: AbortSignal,
) {
  const params = new URLSearchParams()
  if (hostname) params.set("hostname", hostname)
  if (limit !== undefined) params.set("limit", String(limit))
  const query = params.toString()
  return getJson<InvestigationSummary[]>(query ? `${BASE}?${query}` : BASE, signal)
}

/** GET /api/v1/investigations/{id}: one investigation with all its findings. */
export function getInvestigation(id: number, signal?: AbortSignal) {
  return getJson<InvestigationResponse>(`${BASE}/${encodeURIComponent(String(id))}`, signal)
}

/**
 * True when a failed createInvestigation may still have created the investigation: the
 * connection failed, so the request could have reached the server and only the response was
 * lost. The UI should then point to the history instead of inviting a second attempt.
 * An ApiError (the backend answered) means nothing was stored.
 */
export function creationMayHaveSucceeded(error: unknown): boolean {
  return error instanceof NetworkError
}
