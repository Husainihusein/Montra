import type { MetricSnapshot } from "@/api/types"

/** One point on the dashboard's time-series charts. Null values draw as a gap. */
export interface ChartPoint {
  /** Milliseconds since the epoch (UTC). */
  time: number
  cpu: number | null
  memory: number | null
  disk: number | null
  download: number | null
  upload: number | null
}

/** A pause longer than this many typical intervals breaks the line instead of bridging it. */
export const GAP_FACTOR = 3

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b)
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2
}

function toPoint(snapshot: MetricSnapshot): ChartPoint {
  return {
    time: Date.parse(snapshot.timestamp),
    cpu: snapshot.cpu.usage_percent,
    memory: snapshot.memory.usage_percent,
    disk: snapshot.disk.usage_percent,
    download: snapshot.network.download_mb_s,
    upload: snapshot.network.upload_mb_s,
  }
}

/**
 * The agent's usual reporting interval in milliseconds: the median gap between
 * consecutive samples, so a few long outages don't distort it. Undefined for < 2 points.
 */
export function typicalIntervalMs(points: ChartPoint[]): number | undefined {
  if (points.length < 2) return undefined
  return median(points.slice(1).map((point, index) => point.time - points[index].time))
}

/**
 * Turn history into chart points.
 *
 * 1. Sorted by time, oldest first (the API already does this; sorting here keeps the
 *    charts correct whatever order data arrives in).
 * 2. When `windowSamples` is given, only points inside the selected window are kept:
 *    the newest sample back to `windowSamples` x the typical interval (e.g. 100 samples
 *    every 6 s = the last 10 minutes). The API returns the last N samples however old
 *    they are; without this, samples from an agent run hours earlier stretch the time
 *    axis over those hours and squeeze the recent data into a sliver at the edge.
 * 3. Where the agent stopped reporting for longer than GAP_FACTOR x the typical
 *    interval, an all-null point is inserted so the line breaks instead of bridging
 *    the outage.
 */
export function toChartPoints(snapshots: MetricSnapshot[], windowSamples?: number): ChartPoint[] {
  let points = snapshots.map(toPoint).sort((a, b) => a.time - b.time)

  const interval = typicalIntervalMs(points)
  if (interval === undefined) return points

  if (windowSamples !== undefined) {
    const windowStart = points[points.length - 1].time - windowSamples * interval
    points = points.filter((point) => point.time >= windowStart)
  }

  const gapThreshold = interval * GAP_FACTOR
  const result: ChartPoint[] = [points[0]]
  for (let index = 1; index < points.length; index += 1) {
    const previous = points[index - 1]
    const current = points[index]
    if (current.time - previous.time > gapThreshold) {
      result.push({
        time: previous.time + (current.time - previous.time) / 2,
        cpu: null,
        memory: null,
        disk: null,
        download: null,
        upload: null,
      })
    }
    result.push(current)
  }
  return result
}

/**
 * Vertical positions for labels that must not overlap: each label stays as close to
 * its wanted position as possible, at least `minGap` px from its neighbours, and inside
 * [top, bottom]. Returns positions in the same order as `wanted`.
 */
export function spreadLabels(wanted: number[], minGap: number, top: number, bottom: number): number[] {
  const order = wanted.map((y, index) => ({ y, index })).sort((a, b) => a.y - b.y)
  const placed = order.map(({ y }) => Math.min(Math.max(y, top), bottom))

  // Push down to clear the label above...
  for (let i = 1; i < placed.length; i += 1) {
    placed[i] = Math.max(placed[i], placed[i - 1] + minGap)
  }
  // ...then, if that ran past the bottom, push back up from the bottom.
  if (placed.length > 0 && placed[placed.length - 1] > bottom) {
    placed[placed.length - 1] = bottom
    for (let i = placed.length - 2; i >= 0; i -= 1) {
      placed[i] = Math.min(placed[i], placed[i + 1] - minGap)
    }
  }

  const result = new Array<number>(wanted.length)
  order.forEach(({ index }, i) => {
    result[index] = placed[i]
  })
  return result
}
