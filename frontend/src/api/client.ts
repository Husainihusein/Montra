/**
 * Small fetch wrapper for the Montra API.
 *
 * Paths are relative ("/api/v1/..."): in development Vite proxies them to FastAPI
 * (see vite.config.ts), so the browser only ever talks to its own origin.
 */

/** One field FastAPI rejected, e.g. { field: "window_minutes", message: "Input should be..." }. */
export interface FieldError {
  /** Dotted path inside the request, without FastAPI's "body"/"query" prefix; "" if none. */
  field: string
  message: string
}

/** The backend answered with an error status (e.g. 404 when there is no data yet). */
export class ApiError extends Error {
  readonly status: number
  /** Per-field problems from a 422 validation error; empty for other errors. */
  readonly fieldErrors: FieldError[]

  constructor(status: number, message: string, fieldErrors: FieldError[] = []) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

/** The backend could not be reached at all (not running, network down). For a POST this
 * also covers a response lost after the request was sent, so the server may have acted. */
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
  return request<T>(path, { headers: { Accept: "application/json" }, signal })
}

/**
 * POST a JSON body and return the parsed JSON response. Never retried here: a POST can create
 * a record, so repeating it after an unclear failure could create a duplicate.
 */
export async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  })
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch (error) {
    // Let React Query's own cancellations through unchanged.
    if (error instanceof DOMException && error.name === "AbortError") throw error
    throw new NetworkError()
  }

  if (!response.ok) {
    let message = response.statusText || `Request failed (${response.status})`
    let fieldErrors: FieldError[] = []
    try {
      const parsed = parseErrorDetail(await response.json())
      if (parsed) ({ message, fieldErrors } = parsed)
    } catch {
      // Body was not JSON; keep the status text.
    }
    throw new ApiError(response.status, message, fieldErrors)
  }

  return (await response.json()) as T
}

/**
 * FastAPI errors look like {"detail": "..."} or, for validation errors (422), like
 * {"detail": [{"loc": ["body", "window_minutes"], "msg": "...", "input": ...}, ...]}.
 * Only loc and msg are used: "input" echoes the submitted value and is never shown.
 */
function parseErrorDetail(body: unknown): { message: string; fieldErrors: FieldError[] } | null {
  if (!body || typeof body !== "object" || !("detail" in body)) return null
  const { detail } = body
  if (typeof detail === "string") return { message: detail, fieldErrors: [] }
  if (!Array.isArray(detail)) return null

  const fieldErrors = detail.flatMap((item: unknown): FieldError[] => {
    if (!item || typeof item !== "object" || !("msg" in item) || typeof item.msg !== "string") return []
    const loc = "loc" in item && Array.isArray(item.loc) ? item.loc : []
    const path = loc.slice(["body", "query", "path"].includes(String(loc[0])) ? 1 : 0)
    return [{ field: path.map(String).join("."), message: item.msg }]
  })
  if (fieldErrors.length === 0) return null
  const message = fieldErrors
    .map(({ field, message }) => (field ? `${fieldLabel(field)}: ${message}` : message))
    .join("; ")
  return { message, fieldErrors }
}

/** "window_minutes" -> "Window minutes", for messages a person reads. */
function fieldLabel(field: string): string {
  const text = field.replaceAll("_", " ").replaceAll(".", " ")
  return text.charAt(0).toUpperCase() + text.slice(1)
}
