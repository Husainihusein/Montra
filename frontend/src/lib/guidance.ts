import type { ActionKind, EnvironmentNote } from "@/api/types"

/** How each kind of action is described. The label never relies on colour. */
export const ACTION_KIND_COPY: Record<ActionKind, { label: string; description: string }> = {
  advice: {
    label: "Advice",
    description: "No change to the system: a way to plan or organise work differently.",
  },
  runtime: {
    label: "Temporary change",
    description: "Adjusts something that is running now. It takes effect at once and is lost when that process exits; no configuration is saved.",
  },
  configuration: {
    label: "Configuration change",
    description: "A persistent change that stays in place after a restart.",
  },
  disruptive: {
    label: "Disruptive",
    description: "Interrupts running work. Described only: Montra gives no command for it on purpose.",
  },
}

export const ENVIRONMENT_LABELS: Record<EnvironmentNote["environment"], string> = {
  linux: "Linux",
  wsl2: "WSL2",
  "virtual-machine": "Virtual machine",
  container: "Container",
}

/** Shown with every command: its output describes the present, never the investigated window. */
export const COMMAND_PRESENT_NOTE =
  "Shows this machine as it is when you run it, not what happened during the investigation window."

/** Shown with every action: Montra explains, it never acts. */
export const NOT_EXECUTED_NOTE = "Montra never runs this. Any change is made by you, on your machine."
