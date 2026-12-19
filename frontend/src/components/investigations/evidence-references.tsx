import { HardDrive, Network } from "lucide-react"

import type { EvidenceRef } from "@/api/types"
import { formatDateTime } from "@/lib/format"
import { metricLabel } from "@/lib/metric-catalog"
import { formatWindow } from "@/lib/time-window"

/** The devices, mounts and interfaces a finding is about, as text chips. */
export function EvidenceSubjects({ refs }: { refs: EvidenceRef[] }) {
  const subjects = refs.filter((ref) => (ref.kind === "device" || ref.kind === "interface") && (ref.name || ref.path))
  if (subjects.length === 0) return null
  return (
    <ul aria-label="Applies to" className="flex flex-wrap gap-1.5">
      {subjects.map((ref, index) => {
        const Icon = ref.kind === "device" ? HardDrive : Network
        const text =
          ref.kind === "device"
            ? [ref.name && `Device ${ref.name}`, ref.path && `mounted at ${ref.path}`].filter(Boolean).join(", ")
            : `Interface ${ref.name}`
        return (
          <li key={index} className="inline-flex items-center gap-1 rounded-md border bg-muted px-2 py-0.5 font-mono text-xs">
            <Icon aria-hidden className="size-3.5 text-muted-foreground" />
            {text}
          </li>
        )
      })}
    </ul>
  )
}

/** Where a finding's evidence lives, described from its evidence references only. */
export function EvidenceReferences({ refs }: { refs: EvidenceRef[] }) {
  if (refs.length === 0) return <p className="text-xs text-muted-foreground">No evidence references were recorded.</p>
  return (
    <ul className="flex flex-col gap-1 text-xs">
      {refs.map((ref, index) => (
        <li key={index} className="text-muted-foreground">
          <span className="font-medium text-foreground">{KIND_LABEL[ref.kind]}:</span> {describe(ref)}
        </li>
      ))}
    </ul>
  )
}

const KIND_LABEL: Record<EvidenceRef["kind"], string> = {
  series: "Samples",
  snapshot: "Snapshot",
  device: "Device",
  interface: "Interface",
  window: "Time window",
}

function metric(ref: EvidenceRef): string {
  return ref.metric ? `${metricLabel(ref.metric)} (${ref.metric})` : ""
}

function describe(ref: EvidenceRef): string {
  const note = ref.note ? ` (${ref.note})` : ""
  const range = ref.start && ref.end ? formatWindow(ref.start, ref.end) : ""
  switch (ref.kind) {
    case "series":
      return [metric(ref), range].filter(Boolean).join(", ") + note
    case "snapshot":
      return (
        [
          ref.snapshot_id !== null && `#${ref.snapshot_id}`,
          ref.timestamp && `at ${formatDateTime(Date.parse(ref.timestamp))}`,
          ref.metric && `${metric(ref)} = ${ref.value ?? "not recorded"}`,
        ]
          .filter(Boolean)
          .join(", ") + note
      )
    case "device":
      return [ref.name ? ref.name : "name not recorded", ref.path && `mounted at ${ref.path}`].filter(Boolean).join(", ") + note
    case "interface":
      return [ref.name, ref.value !== null && `value ${ref.value}`].filter(Boolean).join(", ") + note
    case "window":
      return (range || "not recorded") + (ref.value !== null ? `, ${ref.value} s` : "") + note
  }
}
