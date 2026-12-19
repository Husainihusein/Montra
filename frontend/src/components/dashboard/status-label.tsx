import { CircleAlert, CircleCheck, OctagonAlert } from "lucide-react"

import type { Status } from "@/lib/thresholds"
import { cn } from "@/lib/utils"

const STATUS = {
  ok: { label: "Normal", icon: CircleCheck, color: "text-status-ok" },
  warning: { label: "Warning", icon: CircleAlert, color: "text-status-warning" },
  critical: { label: "Critical", icon: OctagonAlert, color: "text-status-critical" },
} as const

/**
 * A status shown as a coloured icon plus a text label, so the meaning never depends on
 * colour alone. The text uses normal text colours; only the icon carries the status colour.
 */
export function StatusLabel({ status, className }: { status: Status; className?: string }) {
  const { label, icon: Icon, color } = STATUS[status]
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs", className)}>
      <Icon aria-hidden className={cn("size-3.5", color)} />
      <span className={status === "ok" ? "text-muted-foreground" : "font-medium"}>{label}</span>
    </span>
  )
}
