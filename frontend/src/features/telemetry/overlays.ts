import type { Detection } from '@/types/detection'

/** [start, end] in epoch milliseconds. */
type Interval = [number, number]

export interface Overlays {
  anomalies: Interval[]
  gaps: Interval[]
}

export const NO_OVERLAYS: Overlays = { anomalies: [], gaps: [] }

export const OVERLAY_STYLE = {
  anomalies: { fill: 'var(--warning)', opacity: 0.22 },
  gaps: { fill: 'var(--destructive)', opacity: 0.22 },
}

/**
 * A multivariate detection marks its strongest metric, and others only from the deviation that
 * counts as medium severity: smaller ones are often just noise at the peak of the anomaly.
 */
const NOTABLE_DEVIATION = 6

const concerns = (detection: Detection, metric: string) =>
  detection.metric === metric ||
  detection.features.some(
    (feature, rank) =>
      feature.metric === metric &&
      (rank === 0 || Math.abs(feature.deviation) >= NOTABLE_DEVIATION),
  )

/** Joins overlapping windows, so that areas found twice are not drawn darker. */
function union(intervals: Interval[]): Interval[] {
  const merged: Interval[] = []
  for (const [start, end] of intervals.toSorted((a, b) => a[0] - b[0])) {
    const last = merged.at(-1)
    if (last && start <= last[1]) last[1] = Math.max(last[1], end)
    else merged.push([start, end])
  }
  return merged
}

export function overlaysFor(metric: string, detections: Detection[]): Overlays {
  const relevant = detections.filter((detection) => concerns(detection, metric))
  const windows = (gaps: boolean) =>
    union(
      relevant
        .filter((detection) => (detection.detector === 'gap') === gaps)
        .map(({ started_at, ended_at }) => [Date.parse(started_at), Date.parse(ended_at)]),
    )
  return { anomalies: windows(false), gaps: windows(true) }
}
