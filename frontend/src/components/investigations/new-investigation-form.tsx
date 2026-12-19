import { CircleAlert, Search, TriangleAlert } from "lucide-react"
import { useId, useState, type FormEvent, type ReactNode } from "react"
import { useNavigate } from "react-router"

import { ApiError } from "@/api/client"
import { creationDefinitelyFailed, isUnreachable } from "@/api/investigations"
import type { InvestigationRequest, InvestigationScope } from "@/api/types"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useCreateInvestigation } from "@/hooks/use-investigations"
import { SCOPE_OPTIONS, WINDOW_OPTIONS } from "@/lib/investigation-options"
import { formatWindowLength, localTimeZone, parseLocalDateTime, toLocalDateTimeValue } from "@/lib/time-window"
import { cn } from "@/lib/utils"

type Field = "host" | "scope" | "window" | "end"
type FieldErrors = Partial<Record<Field, string>>
type EndMode = "now" | "custom"

/** Backend request fields (as in FastAPI's 422 "loc") -> form fields. */
const API_FIELDS: Record<string, Field> = {
  hostname: "host",
  scope: "scope",
  window_minutes: "window",
  window_end: "end",
}

interface NewInvestigationFormProps {
  /** The host the dashboard reports on; pre-fills the host field until the user edits it. */
  defaultHost?: string
}

/**
 * Start an investigation: host, scope, window length and when the window ends (now, or a
 * chosen local time). On success it opens the result. A request is sent once; after an
 * uncertain failure the form points to the history rather than inviting a duplicate.
 */
export function NewInvestigationForm({ defaultHost }: NewInvestigationFormProps) {
  const navigate = useNavigate()
  const create = useCreateInvestigation()
  const ids = useId()

  // null until the user types: then the field follows defaultHost as it loads.
  const [hostInput, setHostInput] = useState<string | null>(null)
  const [scope, setScope] = useState<InvestigationScope>("all")
  const [windowMinutes, setWindowMinutes] = useState(WINDOW_OPTIONS[0].minutes)
  const [endMode, setEndMode] = useState<EndMode>("now")
  const [customEnd, setCustomEnd] = useState("")
  const [clientErrors, setClientErrors] = useState<FieldErrors>({})

  const host = hostInput ?? defaultHost ?? ""
  const server = describeServerError(create.error)
  const errors: FieldErrors = { ...server.fields, ...clientErrors }

  /** Any edit clears the previous attempt's messages. */
  function edited<T>(apply: (value: T) => void) {
    return (value: T) => {
      apply(value)
      setClientErrors({})
      if (create.isError) create.reset()
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (create.isPending) return

    const found: FieldErrors = {}
    const hostname = host.trim()
    if (!hostname) found.host = "Enter a host name."
    let windowEnd: string | undefined
    if (endMode === "custom") {
      const end = parseLocalDateTime(customEnd)
      if (!end) found.end = "Choose the date and time the window ends."
      else if (end.getTime() > Date.now()) found.end = "The end time can't be in the future."
      else windowEnd = end.toISOString()
    }
    setClientErrors(found)
    if (Object.keys(found).length > 0) return

    const request: InvestigationRequest = { hostname, scope, window_minutes: windowMinutes }
    if (windowEnd) request.window_end = windowEnd
    create.mutate(request, { onSuccess: (investigation) => void navigate(`/investigations/${investigation.id}`) })
  }

  const endTime = endMode === "custom" ? parseLocalDateTime(customEnd) : null

  return (
    <form noValidate onSubmit={submit} aria-label="New investigation" className="flex flex-col gap-4 px-2 pt-1">
      <FormField id={`${ids}-host`} label="Host" error={errors.host}>
        {(describedBy) => (
          <Input
            id={`${ids}-host`}
            name="hostname"
            autoComplete="off"
            spellCheck={false}
            value={host}
            placeholder={defaultHost ? undefined : "Host name, as the agent reports it"}
            aria-invalid={errors.host ? true : undefined}
            aria-describedby={describedBy}
            onChange={(event) => edited(setHostInput)(event.target.value)}
          />
        )}
      </FormField>

      <Choice
        legend="Scope"
        name="scope"
        options={SCOPE_OPTIONS.map((option) => ({ value: option.value, label: option.label }))}
        value={scope}
        onChange={edited(setScope)}
        error={errors.scope}
      />

      <Choice
        legend="Window"
        name="window"
        options={WINDOW_OPTIONS.map((option) => ({ value: String(option.minutes), label: option.label }))}
        value={String(windowMinutes)}
        onChange={edited((value: string) => setWindowMinutes(Number(value)))}
        error={errors.window}
      />

      <div className="flex flex-col gap-2">
        <Choice
          legend="Ending"
          name="end"
          options={[
            { value: "now", label: "Now" },
            { value: "custom", label: "At a time" },
          ]}
          value={endMode}
          onChange={edited((value: string) => {
            setEndMode(value as EndMode)
            // Start from the current minute, so the picker opens somewhere sensible.
            if (value === "custom" && !customEnd) setCustomEnd(toLocalDateTimeValue(new Date()))
          })}
          error={endMode === "now" ? errors.end : undefined}
        />
        {endMode === "custom" && (
          <FormField
            id={`${ids}-end`}
            label="Window ends at"
            hint={`Your local time (${localTimeZone()}).`}
            error={errors.end}
          >
            {(describedBy) => (
              <Input
                id={`${ids}-end`}
                type="datetime-local"
                name="window_end"
                step={60}
                max={toLocalDateTimeValue(new Date())}
                value={customEnd}
                aria-invalid={errors.end ? true : undefined}
                aria-describedby={describedBy}
                onChange={(event) => edited(setCustomEnd)(event.target.value)}
                className="w-auto"
              />
            )}
          </FormField>
        )}
      </div>

      <p className="text-xs text-muted-foreground">
        Checks the {formatWindowLength(windowMinutes)} of stored metrics{" "}
        {endMode === "now"
          ? "ending when you start it"
          : endTime
            ? `ending ${endTime.toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}`
            : "ending at the time you choose"}
        . It reads data Montra already collected and changes nothing on the host.
      </p>

      {server.alert && <FormAlert {...server.alert} />}

      <div>
        <Button type="submit" disabled={create.isPending} aria-disabled={create.isPending}>
          <Search aria-hidden />
          {create.isPending ? "Investigating…" : "Investigate"}
        </Button>
      </div>
    </form>
  )
}

interface ServerErrorView {
  fields: FieldErrors
  alert?: { tone: "uncertain" | "error"; title: string; body: string }
}

/**
 * What to show for a failed create. Only a 404 or 422 guarantees nothing was stored (see
 * creationDefinitelyFailed); every other failure is reported as "may have been created".
 */
function describeServerError(error: Error | null): ServerErrorView {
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

function FormAlert({ tone, title, body }: NonNullable<ServerErrorView["alert"]>) {
  const Icon = tone === "uncertain" ? TriangleAlert : CircleAlert
  return (
    <div role="alert" className="flex gap-2 rounded-md border px-3 py-2 text-xs">
      <Icon
        aria-hidden
        className={cn("mt-px size-4 shrink-0", tone === "uncertain" ? "text-status-warning-strong" : "text-status-critical")}
      />
      <p className="text-muted-foreground">
        <span className="font-medium text-foreground">{title}</span> {body}
      </p>
    </div>
  )
}

interface FormFieldProps {
  id: string
  label: string
  hint?: string
  error?: string
  /** Renders the control, given the ids that describe it (hint and error). */
  children: (describedBy: string | undefined) => ReactNode
}

function FormField({ id, label, hint, error, children }: FormFieldProps) {
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-xs font-medium">
        {label}
      </label>
      {children(describedBy)}
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
      {error && <FieldError id={`${id}-error`}>{error}</FieldError>}
    </div>
  )
}

function FieldError({ id, children }: { id: string; children: ReactNode }) {
  return (
    <p id={id} className="flex items-start gap-1 text-xs text-foreground">
      <CircleAlert aria-hidden className="mt-px size-3.5 shrink-0 text-status-critical" />
      {children}
    </p>
  )
}

interface ChoiceProps<T extends string> {
  legend: string
  name: string
  options: { value: T; label: string }[]
  value: T
  onChange: (value: T) => void
  error?: string
}

/** A row of options as native radio buttons (arrow keys move between them), styled as a segmented control. */
function Choice<T extends string>({ legend, name, options, value, onChange, error }: ChoiceProps<T>) {
  const errorId = useId()
  return (
    <fieldset className="flex flex-col gap-1.5" aria-describedby={error ? errorId : undefined}>
      <legend className="mb-1.5 text-xs font-medium">{legend}</legend>
      <div className="flex flex-wrap gap-1">
        {options.map((option) => (
          <label key={option.value} className="relative">
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
              className="peer sr-only"
            />
            <span
              className={cn(
                "inline-flex h-7 cursor-pointer items-center rounded-md border px-2.5 text-xs font-medium whitespace-nowrap transition-colors select-none",
                "text-muted-foreground hover:text-foreground",
                "peer-checked:border-foreground/40 peer-checked:bg-muted peer-checked:text-foreground",
                "peer-focus-visible:ring-3 peer-focus-visible:ring-ring/50",
              )}
            >
              {option.label}
            </span>
          </label>
        ))}
      </div>
      {error && <FieldError id={errorId}>{error}</FieldError>}
    </fieldset>
  )
}
