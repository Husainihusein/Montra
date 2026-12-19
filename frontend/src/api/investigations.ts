import { ApiError, NetworkError, getJson, postJson } from "@/api/client"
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

/** Gateway answers: a proxy in front of the backend (Vite's in development) could not get a
 * response, which happens both when the backend is down and when it fails mid-request. */
const GATEWAY_STATUSES = new Set([502, 503, 504])

/**
 * True when a failed createInvestigation may still have created the investigation: the
 * connection failed, or a proxy lost the backend's answer, so the request could have been
 * processed and only the response lost. The UI should then point to the history instead of
 * inviting a second attempt. Any other ApiError came from the backend itself, which stores
 * nothing when it rejects a request or fails (one transaction, rolled back).
 */
export function creationMayHaveSucceeded(error: unknown): boolean {
  return error instanceof NetworkError || (error instanceof ApiError && GATEWAY_STATUSES.has(error.status))
}

/** True when the backend could not be reached, directly or through a proxy. */
export function isUnreachable(error: unknown): boolean {
  return error instanceof NetworkError || (error instanceof ApiError && GATEWAY_STATUSES.has(error.status))
}
