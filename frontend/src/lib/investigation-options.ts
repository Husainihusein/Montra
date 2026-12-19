import type { InvestigationScope } from "@/api/types"

/** What an investigation can cover. "all" runs every rule. */
export const SCOPE_OPTIONS: readonly { value: InvestigationScope; label: string }[] = [
  { value: "all", label: "All" },
  { value: "cpu", label: "CPU" },
  { value: "memory", label: "Memory" },
  { value: "disk", label: "Disk" },
  { value: "network", label: "Network" },
]

/** Window lengths offered in the form (the backend accepts 5 to 1440 minutes). */
export const WINDOW_OPTIONS: readonly { minutes: number; label: string }[] = [
  { minutes: 15, label: "15 min" },
  { minutes: 60, label: "1 hour" },
  { minutes: 360, label: "6 hours" },
  { minutes: 1440, label: "24 hours" },
]

export function scopeLabel(scope: InvestigationScope): string {
  return SCOPE_OPTIONS.find((option) => option.value === scope)?.label ?? scope
}
