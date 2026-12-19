/**
 * Small fetch wrapper for the Montra API.
 *
 * Paths are relative ("/api/v1/..."): in development Vite proxies them to FastAPI
 * (see vite.config.ts), so the browser only ever talks to its own origin.
 */

/** The backend answered with an error status (e.g. 404 when there is no data yet). */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

/** The backend could not be reached at all (not running, network down). */
export class NetworkError extends Error {
  constructor(message = "Could not reach the Montra backend") {
    super(message)
    this.name = "NetworkError"
  }
}

export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, { headers: { Accept: "application/json" }, signal })
  } catch (error) {
    // Let React Query's own cancellations through unchanged.
    if (error instanceof DOMException && error.name === "AbortError") throw error
    throw new NetworkError()
  }

  if (!response.ok) {
    // FastAPI errors look like {"detail": "..."}; fall back to the status text.
    let message = response.statusText || `Request failed (${response.status})`
    try {
      const body: unknown = await response.json()
      if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
        message = body.detail
      }
    } catch {
      // Body was not JSON; keep the status text.
    }
    throw new ApiError(response.status, message)
  }

  return (await response.json()) as T
}
