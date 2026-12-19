import type { RefreshInterval } from "@/hooks/use-metrics"

/** History windows, expressed as sample counts (the API's `limit`). */
export const TIME_RANGES = [
  { limit: 100, label: "Last 100 samples", hint: "≈10 min" },
  { limit: 300, label: "Last 300 samples", hint: "≈30 min" },
  { limit: 1000, label: "Last 1000 samples", hint: "≈1.7 h" },
] as const

export const REFRESH_INTERVALS: { value: RefreshInterval; label: string }[] = [
  { value: 0, label: "Off" },
  { value: 5000, label: "5s" },
  { value: 10000, label: "10s" },
  { value: 30000, label: "30s" },
]
