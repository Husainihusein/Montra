import type { LessonCommand, PlaceholderKind } from "@/api/types"

/**
 * Filling a read-only lesson command with a finding's subject, e.g. `iostat -x 1 {device}` with
 * the device "sdd". Mirrors backend/app/learning/schemas.py (PLACEHOLDER_PATTERNS and
 * PLACEHOLDER_EXAMPLES; a test keeps them equal). The backend only sends values that match, and
 * the frontend checks again before inserting one, so no shell syntax can reach a command a
 * learner copies. A missing or unsafe value is replaced by a labelled example instead.
 */
export const PLACEHOLDER_PATTERNS: Record<PlaceholderKind, RegExp> = {
  device: /^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$/,
  mount: /^\/(?:(?!\.\.?(?:\/|$))[A-Za-z0-9_.-]+(?:\/(?!\.\.?(?:\/|$))[A-Za-z0-9_.-]+)*)?$/,
  interface: /^[A-Za-z0-9][A-Za-z0-9_.-]{0,14}$/,
}

export const PLACEHOLDER_EXAMPLES: Record<PlaceholderKind, string> = { device: "sda", mount: "/", interface: "eth0" }

const PLACEHOLDER_NOUNS: Record<PlaceholderKind, string> = {
  device: "block device",
  mount: "mount point",
  interface: "network interface",
}

export type CommandPart =
  | { kind: "text"; text: string }
  | { kind: "value"; placeholder: PlaceholderKind; text: string; source: "finding" | "example" }

export interface FilledCommand {
  /** The command as it would be copied. */
  text: string
  parts: CommandPart[]
  /** Placeholders filled with an example, which the learner should replace. */
  examples: { placeholder: PlaceholderKind; example: string; noun: string }[]
}

const isPlaceholder = (name: string): name is PlaceholderKind => name in PLACEHOLDER_PATTERNS

export function isSafePlaceholderValue(kind: PlaceholderKind, value: string): boolean {
  return PLACEHOLDER_PATTERNS[kind].test(value)
}

export function fillCommand(
  command: Pick<LessonCommand, "template">,
  values: Partial<Record<PlaceholderKind, string>>,
): FilledCommand {
  const parts: CommandPart[] = []
  const examples: FilledCommand["examples"] = []
  let last = 0
  for (const match of command.template.matchAll(/\{([a-z_]+)\}/g)) {
    const name = match[1]
    if (match.index > last) parts.push({ kind: "text", text: command.template.slice(last, match.index) })
    last = match.index + match[0].length
    if (!isPlaceholder(name)) {
      // The backend rejects unknown placeholders; keep the text as it is if one ever arrives.
      parts.push({ kind: "text", text: match[0] })
      continue
    }
    const value = values[name]
    if (value !== undefined && isSafePlaceholderValue(name, value)) {
      parts.push({ kind: "value", placeholder: name, text: value, source: "finding" })
    } else {
      parts.push({ kind: "value", placeholder: name, text: PLACEHOLDER_EXAMPLES[name], source: "example" })
      if (!examples.some((example) => example.placeholder === name)) {
        examples.push({ placeholder: name, example: PLACEHOLDER_EXAMPLES[name], noun: PLACEHOLDER_NOUNS[name] })
      }
    }
  }
  if (last < command.template.length) parts.push({ kind: "text", text: command.template.slice(last) })
  return { text: parts.map((part) => part.text).join(""), parts, examples }
}
