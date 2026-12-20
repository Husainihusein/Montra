import { Check, Copy } from "lucide-react"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"

type CopyState = "idle" | "copied" | "failed"

/**
 * Copies a read-only command to the clipboard. Copying is all it does: nothing is run. Used only
 * for lesson commands, which the backend checks against its read-only allowlist; examples of
 * changes (runtime or configuration actions) never get this button.
 */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const [state, setState] = useState<CopyState>("idle")

  useEffect(() => {
    if (state === "idle") return
    const timer = window.setTimeout(() => setState("idle"), 2500)
    return () => window.clearTimeout(timer)
  }, [state])

  async function copy() {
    try {
      // Missing outside secure contexts (plain http on another host): report it, don't throw.
      if (!navigator.clipboard) throw new Error("Clipboard unavailable")
      await navigator.clipboard.writeText(text)
      setState("copied")
    } catch {
      setState("failed")
    }
  }

  return (
    <span className="flex items-center gap-2">
      <Button type="button" variant="outline" size="sm" onClick={() => void copy()} aria-label={label}>
        {state === "copied" ? <Check aria-hidden /> : <Copy aria-hidden />}
        {state === "copied" ? "Copied" : "Copy"}
      </Button>
      <span role="status" className="text-xs text-muted-foreground">
        {state === "failed" && "Couldn't copy. Select the command and copy it yourself."}
        {state === "copied" && <span className="sr-only">Copied to the clipboard.</span>}
      </span>
    </span>
  )
}
