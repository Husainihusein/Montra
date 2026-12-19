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
 * Answers to POST /api/v1/investigations that guarantee nothing was stored. Both are decided
 * before the backend writes anything:
 * - 422: request validation, or the window_end-in-the-future check, before any database work;
 * - 404: the unknown-host check, before the investigation is added to the session.
 * A 500 is not in this list: it can come from a failed COMMIT (which PostgreSQL may still have
 * applied) or from building the response after the commit.
 */
const DEFINITELY_NOT_CREATED_STATUSES = new Set([404, 422])

/** True only when a failed createInvestigation certainly stored nothing. */
export function creationDefinitelyFailed(error: unknown): boolean {
  return error instanceof ApiError && DEFINITELY_NOT_CREATED_STATUSES.has(error.status)
}

/**
 * True when a failed createInvestigation may still have created the investigation: every
 * failure except those in creationDefinitelyFailed. That includes a lost connection, gateway
 * errors, any 5xx, other statuses, and a success response that could not be read. The UI
 * should then point to the history instead of inviting a second attempt, and must not say
 * that nothing was stored.
 */
export function creationMayHaveSucceeded(error: unknown): boolean {
  return !creationDefinitelyFailed(error)
}

/** True when the backend could not be reached, directly or through a proxy. */
export function isUnreachable(error: unknown): boolean {
  return error instanceof NetworkError || (error instanceof ApiError && GATEWAY_STATUSES.has(error.status))
}
