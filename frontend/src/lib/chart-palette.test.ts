/**
 * The chart series colours (--chart-1..3 in index.css), checked with the same gates as the
 * dataviz palette validator, so a later edit can't quietly make two series hard to tell apart.
 *
 * Colour difference is Euclidean distance in OKLab x 100 (ΔE). Colour-vision deficiency uses the
 * Machado, Oliveira & Fernandes (2009) severity-1.0 simulation the validator's thresholds are
 * calibrated to. Gates, checked for every pair (any two series may share a chart):
 * - min(protan, deutan) ΔE >= 8 (the validator's CVD target);
 * - unsimulated ΔE >= 15 (normal-vision floor);
 * - dark theme: each colour >= 3:1 against the chart surface. In light, orange and aqua are
 *   below 3:1 on white by design (documented in index.css), so charts always label series.
 */

import { describe, expect, it } from "vitest"

import css from "@/index.css?raw"

function tokens(block: "root" | "dark"): Record<string, string> {
  const selector = block === "root" ? /:root\s*\{([^}]*)\}/ : /\.dark\s*\{([^}]*)\}/
  const body = css.match(selector)?.[1] ?? ""
  return Object.fromEntries([...body.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\b/g)].map((m) => [m[1], m[2]]))
}

const light = tokens("root")
const dark = { ...light, ...tokens("dark") }
const SERIES = ["chart-1", "chart-2", "chart-3"]

type Vector = [number, number, number]

const toLinear = (hex: string): Vector =>
  [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }) as Vector

const MACHADO: Record<"protan" | "deutan", Vector[]> = {
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
}

function simulate([r, g, b]: Vector, kind: keyof typeof MACHADO): Vector {
  const clamp = (c: number) => Math.max(0, Math.min(1, c))
  return MACHADO[kind].map(([x, y, z]) => clamp(x * r + y * g + z * b)) as Vector
}

function oklab([r, g, b]: Vector): Vector {
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

function deltaE(a: string, b: string, kind?: keyof typeof MACHADO): number {
  const [x, y] = [a, b].map((hex) => oklab(kind ? simulate(toLinear(hex), kind) : toLinear(hex)))
  return 100 * Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2])
}

function contrast(a: string, b: string): number {
  const luminance = (hex: string) => {
    const [r, g, b] = toLinear(hex)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const [high, low] = [luminance(a), luminance(b)].sort((p, q) => q - p)
  return (high + 0.05) / (low + 0.05)
}

const pairs = SERIES.flatMap((a, i) => SERIES.slice(i + 1).map((b) => [a, b] as const))

describe("chart series palette", () => {
  it("keeps the existing series colours and adds the validated aqua as slot 3", () => {
    expect(SERIES.map((token) => light[token])).toEqual(["#257de0", "#f47230", "#00b894"])
    expect(SERIES.map((token) => dark[token])).toEqual(["#338ced", "#e76624", "#00a888"])
  })

  it("exposes every series colour to Tailwind", () => {
    for (const token of SERIES) expect(css).toContain(`--color-${token}: var(--${token});`)
  })

  for (const [theme, values] of Object.entries({ light, dark })) {
    it.each(pairs)(`${theme}: %s and %s stay apart for colour-blind readers (ΔE >= 8)`, (a, b) => {
      const worst = Math.min(deltaE(values[a], values[b], "protan"), deltaE(values[a], values[b], "deutan"))
      expect(worst).toBeGreaterThanOrEqual(8)
    })

    it.each(pairs)(`${theme}: %s and %s stay apart in normal vision (ΔE >= 15)`, (a, b) => {
      expect(deltaE(values[a], values[b])).toBeGreaterThanOrEqual(15)
    })
  }

  it("dark: every series colour is at least 3:1 on the chart surface", () => {
    for (const token of SERIES) expect(contrast(dark[token], dark.panel), token).toBeGreaterThanOrEqual(3)
  })

  it("matches the validator's figures for the worst pairs", () => {
    // From validate_palette.js: light deutan 12.6 / normal 23.0, dark deutan 12.8 / normal 19.4.
    expect(deltaE(light["chart-3"], light["chart-2"], "deutan")).toBeCloseTo(12.6, 1)
    expect(deltaE(light["chart-3"], light["chart-1"])).toBeCloseTo(23.0, 1)
    expect(deltaE(dark["chart-3"], dark["chart-2"], "deutan")).toBeCloseTo(12.8, 1)
    expect(deltaE(dark["chart-3"], dark["chart-1"])).toBeCloseTo(19.4, 1)
  })
})
