import { describe, expect, it } from "vitest"

import { PLACEHOLDER_EXAMPLES, PLACEHOLDER_PATTERNS, fillCommand, isSafePlaceholderValue } from "@/lib/commands"
import learningSchemas from "../../../backend/app/learning/schemas.py?raw"

describe("fillCommand", () => {
  it("fills a placeholder with the finding's subject", () => {
    const filled = fillCommand({ template: "iostat -x 1 3 {device}" }, { device: "sdd" })

    expect(filled.text).toBe("iostat -x 1 3 sdd")
    expect(filled.parts).toEqual([
      { kind: "text", text: "iostat -x 1 3 " },
      { kind: "value", placeholder: "device", text: "sdd", source: "finding" },
    ])
    expect(filled.examples).toEqual([])
  })

  it("uses a labelled example when the finding names no subject", () => {
    const filled = fillCommand({ template: "ip -s link show {interface}" }, {})

    expect(filled.text).toBe("ip -s link show eth0")
    expect(filled.examples).toEqual([{ placeholder: "interface", example: "eth0", noun: "network interface" }])
  })

  it.each(["sda; reboot", "$(reboot)", "a b", "`id`", "../etc", ""])("never inserts an unsafe device name (%s)", (value) => {
    const filled = fillCommand({ template: "iostat -x 1 3 {device}" }, { device: value })

    expect(filled.text).toBe("iostat -x 1 3 sda")
    expect(filled.parts[1]).toMatchObject({ source: "example" })
  })

  it("lists a repeated example once and keeps text around placeholders", () => {
    const filled = fillCommand({ template: "df -h {mount} | grep {mount}" }, {})

    expect(filled.text).toBe("df -h / | grep /")
    expect(filled.examples).toHaveLength(1)
  })

  it("leaves a command without placeholders unchanged", () => {
    expect(fillCommand({ template: "vmstat 1 5" }, { device: "sdd" })).toEqual({
      text: "vmstat 1 5",
      parts: [{ kind: "text", text: "vmstat 1 5" }],
      examples: [],
    })
  })

  it("keeps an unknown placeholder as text rather than guessing", () => {
    expect(fillCommand({ template: "cat {pid}" }, {}).text).toBe("cat {pid}")
  })
})

describe("placeholder patterns", () => {
  it.each([
    ["mount", "/", true],
    ["mount", "/srv/data_1", true],
    ["mount", "/srv/../etc", false],
    ["mount", "/srv/./x", false],
    ["mount", "relative", false],
    ["interface", "br-1a2b3c4d5e6f", true],
    ["interface", "a-very-long-name", false],
    ["device", "nvme0n1p2", true],
    ["device", "-rf", false],
  ] as const)("%s %s is safe: %s", (kind, value, safe) => {
    expect(isSafePlaceholderValue(kind, value)).toBe(safe)
  })

  it("match the backend's patterns and examples", () => {
    const patterns = learningSchemas.match(/^PLACEHOLDER_PATTERNS[^{]*\{([\s\S]*?)^\}/m)?.[1] ?? ""
    const backend = Object.fromEntries([...patterns.matchAll(/"(\w+)": r"([^"]+)"/g)].map((m) => [m[1], m[2]]))
    const frontend = Object.fromEntries(
      Object.entries(PLACEHOLDER_PATTERNS).map(([kind, pattern]) => [kind, pattern.source.replaceAll("\\/", "/")]),
    )
    expect(frontend).toEqual(backend)

    const examples = learningSchemas.match(/^PLACEHOLDER_EXAMPLES[^=]*= \{([^}]*)\}/m)?.[1] ?? ""
    expect(Object.fromEntries([...examples.matchAll(/"(\w+)": "([^"]+)"/g)].map((m) => [m[1], m[2]]))).toEqual(
      PLACEHOLDER_EXAMPLES,
    )
  })
})
