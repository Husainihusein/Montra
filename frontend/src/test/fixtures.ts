import type { Finding, InvestigationResponse, MetricSnapshot, Thresholds } from "@/api/types"
import { REAL_INVESTIGATION } from "@/test/investigation-fixture"

/** A snapshot shaped exactly like GET /api/v1/metrics/latest returns. */
export function makeSnapshot(overrides: Partial<MetricSnapshot> = {}): MetricSnapshot {
  return {
    id: 9,
    timestamp: "2026-12-18T03:43:42Z",
    system: { hostname: "montra-dev", os: "Linux 6.18.33.2-microsoft-standard-WSL2" },
    cpu: { usage_percent: 7.5, logical_cores: 8, physical_cores: 4 },
    memory: { total_gb: 15.5, used_gb: 3.21, available_gb: 11.87, usage_percent: 23.4 },
    disk: { path: "/", total_gb: 1006.85, used_gb: 12.4, free_gb: 943.2, usage_percent: 1.3 },
    network: {
      bytes_sent: 48213004,
      bytes_received: 913552210,
      elapsed_seconds: 6.0,
      upload_mb_s: 0.0123,
      download_mb_s: 1.874,
    },
    ...overrides,
  }
}

/** A JSON fetch Response. */
export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

/** 2026-12-18 03:42:53 UTC: the first sample in the real history when the chart bug was reported. */
export const TIMELINE_START = Date.UTC(2026, 11, 18, 3, 42, 53)

/** A snapshot `seconds` after TIMELINE_START. */
export function snapshotAt(seconds: number, overrides: Partial<MetricSnapshot> = {}): MetricSnapshot {
  const timestamp = new Date(TIMELINE_START + seconds * 1000).toISOString().replace(".000Z", "Z")
  return makeSnapshot({ id: Math.round(seconds), timestamp, ...overrides })
}

/** `count` samples every 6 s (the agent's interval), starting `start` seconds after TIMELINE_START. */
export function sampleRun(start: number, count: number): MetricSnapshot[] {
  return Array.from({ length: count }, (_, index) => snapshotAt(start + index * 6))
}

/**
 * The timeline the real backend returned when the chart bug was reported: 9 samples
 * from a first agent run (03:42:53–03:43:41 UTC), a 52,108-second pause, then the
 * current run every 6 seconds. GET /history?limit=100 returned all of it.
 */
export function reportedTimeline(currentRunSamples: number): MetricSnapshot[] {
  return [...sampleRun(0, 9), ...sampleRun(48 + 52_108, currentRunSamples)]
}

/** Thresholds shaped exactly like GET /api/v1/thresholds returns (the backend's values). */
export function makeThresholds(): Thresholds {
  return {
    cpu: { warning: 75, critical: 90 },
    memory: { warning: 80, critical: 90 },
    disk: { warning: 80, critical: 90 },
  }
}

/** A finding shaped like the backend's (a copy of the real cpu finding), with overrides. */
export function makeFinding(overrides: Partial<Finding> = {}): Finding {
  const base = REAL_INVESTIGATION.findings.find((finding) => finding.category === "cpu")!
  return { ...structuredClone(base), ...overrides }
}

/** An investigation shaped like the backend's (a copy of the real response), with overrides. */
export function makeInvestigation(overrides: Partial<InvestigationResponse> = {}): InvestigationResponse {
  return { ...structuredClone(REAL_INVESTIGATION), ...overrides }
}
