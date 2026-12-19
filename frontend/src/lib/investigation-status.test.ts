import { describe, expect, it } from "vitest"

import type { InvestigationStatus } from "@/api/types"
import css from "@/index.css?raw"
import { INVESTIGATION_STATUSES, STATUS_COPY, worstStatus } from "@/lib/investigation-status"
import backendSchemas from "../../../backend/app/investigations/schemas.py?raw"

describe("worstStatus", () => {
  it.each<[InvestigationStatus[], InvestigationStatus]>([
    // Only all-ok gives ok.
    [["ok"], "ok"],
    [["ok", "ok", "ok"], "ok"],
    // Without critical, warning or info, any unknown makes the result unknown.
    [["ok", "unknown"], "unknown"],
    [["unknown", "ok", "ok", "ok"], "unknown"],
    [["unknown"], "unknown"],
    [["unknown", "unknown"], "unknown"],
    // Critical, warning and info outrank unknown, by severity.
    [["info", "unknown", "ok"], "info"],
    [["warning", "info", "unknown"], "warning"],
    [["critical", "warning", "info", "ok", "unknown"], "critical"],
    [["ok", "warning"], "warning"],
    [["info", "ok"], "info"],
    [["unknown", "critical"], "critical"],
  ])("%j -> %s", (statuses, expected) => {
    expect(worstStatus(statuses)).toBe(expected)
  })

  it("does not depend on order", () => {
    expect(worstStatus(["unknown", "ok"])).toBe(worstStatus(["ok", "unknown"]))
    expect(worstStatus(["ok", "info", "unknown"])).toBe(worstStatus(["unknown", "info", "ok"]))
  })

  it("never turns unknown into ok, whatever the number of ok findings", () => {
    expect(worstStatus([...Array<InvestigationStatus>(50).fill("ok"), "unknown"])).toBe("unknown")
  })

  it("gives unknown when nothing was evaluated at all", () => {
    expect(worstStatus([])).toBe("unknown")
  })

  it("accepts any iterable", () => {
    expect(worstStatus(new Set<InvestigationStatus>(["ok", "unknown"]))).toBe("unknown")
  })
})

describe("status vocabulary", () => {
  it("labels the five statuses as Critical, Warning, Info, OK and Unknown", () => {
    expect(INVESTIGATION_STATUSES.map((status) => STATUS_COPY[status].label)).toEqual([
      "Critical", "Warning", "Info", "OK", "Unknown",
    ])
  })

  it("says plainly that unknown is not healthy", () => {
    expect(STATUS_COPY.unknown.description).toContain("not a healthy result")
  })
})

/** The quoted values of a backend Literal or tuple, e.g. Status = Literal["critical", ...]. */
function backendValues(pattern: RegExp): string[] {
  const match = backendSchemas.match(pattern)
  if (!match) throw new Error(`Not found in schemas.py: ${pattern}`)
  return [...match[1].matchAll(/"([^"]+)"/g)].map((m) => m[1])
}

describe("alignment with backend/app/investigations/schemas.py", () => {
  it("has the backend's statuses in the backend's display order", () => {
    expect(backendValues(/^STATUS_ORDER[^=]*=\s*\(([^)]*)\)/m)).toEqual([...INVESTIGATION_STATUSES])
    expect(backendValues(/^Status = Literal\[([^\]]*)\]/m)).toEqual([...INVESTIGATION_STATUSES])
  })

  it("has the backend's categories, scopes, aggregations and operators", () => {
    // These lists mirror the unions in src/api/types.ts; if the backend changes, update both.
    expect(backendValues(/^Category = Literal\[([^\]]*)\]/m)).toEqual(["evidence", "cpu", "memory", "disk", "network"])
    expect(backendValues(/^Scope = Literal\[([^\]]*)\]/m)).toEqual(["all", "cpu", "memory", "disk", "network"])
    expect(backendValues(/^InvestigationState = Literal\[([^\]]*)\]/m)).toEqual(["completed"])
    expect(backendValues(/^Aggregation = Literal\[([^\]]*)\]/m)).toEqual([
      "latest", "mean", "p95", "max", "min", "fraction", "total", "rate", "count", "value", "correlation",
    ])
    expect(backendValues(/^Operator = Literal\[([^\]]*)\]/m)).toEqual([">=", ">", "<=", "<", "=="])
    expect(backendValues(/kind: Literal\[([^\]]*)\]/)).toEqual(["series", "snapshot", "device", "interface", "window"])
  })
})

// --- Colour contrast (WCAG 2 relative luminance) ------------------------------------

function tokens(block: "root" | "dark"): Record<string, string> {
  const selector = block === "root" ? /:root\s*\{([^}]*)\}/ : /\.dark\s*\{([^}]*)\}/
  const body = css.match(selector)?.[1] ?? ""
  return Object.fromEntries([...body.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\b/g)].map((m) => [m[1], m[2]]))
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a: string, b: string): number {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (high + 0.05) / (low + 0.05)
}

function hue(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  const max = Math.max(r, g, b)
  const d = max - Math.min(r, g, b)
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4
  return (h * 60 + 360) % 360
}

const light = tokens("root")
// .dark overrides only some tokens; the rest (e.g. --popover in light) inherit from :root.
const dark = { ...light, ...tokens("dark") }
const THEMES = { light, dark }
const SURFACES = ["background", "panel", "muted", "accent", "popover"]
const BADGE_ICONS = ["status-critical", "status-warning-strong", "status-info", "status-ok-strong", "status-unknown"]
const BADGE_TEXT = ["foreground", "muted-foreground"]

describe("status colour contrast", () => {
  for (const [theme, values] of Object.entries(THEMES)) {
    it.each(BADGE_ICONS)(`${theme}: %s icon is at least 3:1 on every surface`, (token) => {
      for (const surface of SURFACES) {
        expect(contrast(values[token], values[surface]), `${token} on ${surface}`).toBeGreaterThanOrEqual(3)
      }
    })

    it.each(BADGE_TEXT)(`${theme}: %s text is at least 4.5:1 on every surface`, (token) => {
      for (const surface of SURFACES) {
        expect(contrast(values[token], values[surface]), `${token} on ${surface}`).toBeGreaterThanOrEqual(4.5)
      }
    })

    it(`${theme}: info is a different blue from the chart blue`, () => {
      expect(Math.abs(hue(values["status-info"]) - hue(values["chart-1"]))).toBeGreaterThanOrEqual(20)
    })
  }

  it("leaves the dashboard's status colours unchanged", () => {
    expect([light["status-ok"], light["status-warning"], light["status-critical"]]).toEqual(["#0aac23", "#e09a00", "#dc3c3d"])
    expect([dark["status-ok"], dark["status-warning"], dark["status-critical"]]).toEqual(["#0aac23", "#fbb315", "#eb6263"])
  })
})
