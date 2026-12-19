import { ApiError } from "@/api/client"
import { creationDefinitelyFailed, isUnreachable } from "@/api/investigations"

/** Fields of the investigation form (and of a re-run, which has no visible fields). */
export type CreateField = "host" | "scope" | "window" | "end"
type FieldErrors = Partial<Record<CreateField, string>>

/** Backend request fields (as in FastAPI's 422 "loc") -> form fields. */
const API_FIELDS: Record<string, CreateField> = {
  hostname: "host",
  scope: "scope",
  window_minutes: "window",
  window_end: "end",
}

export interface CreateErrorView {
  fields: FieldErrors
  alert?: { tone: "uncertain" | "error"; title: string; body: string }
}

/**
 * What to show for a failed create. Only a 404 or 422 guarantees nothing was stored (see
 * creationDefinitelyFailed); every other failure is reported as "may have been created".
 */
export function describeCreateError(error: Error | null): CreateErrorView {
  if (!error) return { fields: {} }
  if (!creationDefinitelyFailed(error)) {
    return { fields: {}, alert: { tone: "uncertain", title: "The investigation may have been created.", body: uncertainReason(error) } }
  }
  if (error instanceof ApiError && error.status === 404) {
    return { fields: { host: error.message } }
  }
  if (error instanceof ApiError && error.status === 422) {
    const fields: FieldErrors = {}
    const other: string[] = []
    for (const { field, message } of error.fieldErrors) {
      const target = API_FIELDS[field.split(".")[0]]
      if (target && !fields[target]) fields[target] = message
      else if (!target) other.push(message)
    }
    if (error.fieldErrors.length === 0) other.push(error.message)
    return {
      fields,
      alert: other.length
        ? { tone: "error", title: "The backend rejected the request.", body: `${other.join(" ")} Nothing was stored.` }
        : undefined,
    }
  }
  return { fields: {} }
}

const CHECK_HISTORY = "Check the history before running it again."

/** Why the outcome is unknown, in words that never claim nothing was stored. */
function uncertainReason(error: Error): string {
  if (isUnreachable(error)) {
    return `The connection to the backend failed before its answer arrived, so Montra can't tell whether it was stored. ${CHECK_HISTORY}`
  }
  if (error instanceof ApiError) {
    return `The backend reported an error ("${error.message.replace(/[.!?]+$/, "")}") that may have happened after the investigation was saved. ${CHECK_HISTORY}`
  }
  return `Montra couldn't read the backend's answer, so it can't tell whether the investigation was stored. ${CHECK_HISTORY}`
}

