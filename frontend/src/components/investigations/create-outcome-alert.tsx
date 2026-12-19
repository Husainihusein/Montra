import { CircleAlert, TriangleAlert } from "lucide-react"

import type { CreateErrorView } from "@/lib/create-outcome"
import { cn } from "@/lib/utils"

/** The message for a failed create: "may have been created" or "rejected, nothing stored". */
export function CreateOutcomeAlert({ tone, title, body }: NonNullable<CreateErrorView["alert"]>) {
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

