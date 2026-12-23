import { Card, CardContent } from '@/components/ui/card'
import { formatSimTime, timeTicks } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { Detection } from '@/types/detection'
import type { SimulationRun } from '@/types/simulation'
import { SEVERITY } from './presentation'

/** Simulated time always starts here (backend `RUN_EPOCH`). */
const RUN_EPOCH = Date.UTC(2026, 0, 1)
const MINUTE = 60_000

const ROW_CLASS =
  'grid grid-cols-[6.5rem_minmax(0,1fr)_3.5rem] items-center gap-3 sm:grid-cols-[15rem_minmax(0,1fr)_3.5rem]'

/** One bar per detection, so the order in which the components were hit is visible. */
export function IncidentTimeline({
  run,
  detections,
}: {
  run: SimulationRun
  detections: Detection[]
}) {
  const interval = run.interval_seconds * 1000
  const first = Math.min(...detections.map((d) => Date.parse(d.started_at)))
  // A detection covers its last point too.
  const last = Math.max(...detections.map((d) => Date.parse(d.ended_at))) + interval
  const margin = Math.max(10 * MINUTE, (last - first) * 0.15)
  const start = Math.max(RUN_EPOCH, first - margin)
  const end = Math.min(RUN_EPOCH + run.points * interval, last + margin)
  const position = (time: number) => `${((time - start) / (end - start)) * 100}%`
  const ticks = timeTicks(start, end)

  return (
    <Card className="py-5">
      <CardContent className="px-5">
        <ol className="space-y-1.5">
          {detections.map((detection) => {
            const from = Date.parse(detection.started_at)
            const to = Date.parse(detection.ended_at) + interval
            const { label, bar } = SEVERITY[detection.severity]
            const time = `${formatSimTime(detection.started_at)}–${formatSimTime(detection.ended_at)}`
            return (
              <li key={detection.id} className={ROW_CLASS} title={detection.explanation}>
                <span className="min-w-0 text-xs leading-tight">
                  <span className="font-medium">{detection.component_key}</span>{' '}
                  <span className="block truncate text-muted-foreground sm:inline">
                    {detection.metric_label}
                  </span>
                  <span className="sr-only">, {time}</span>
                </span>
                <span className="relative h-4 rounded-sm bg-muted/50" aria-hidden>
                  {ticks.map((tick) => (
                    <span
                      key={tick}
                      className="absolute inset-y-0 w-px bg-border"
                      style={{ left: position(tick) }}
                    />
                  ))}
                  <span
                    className={cn('absolute inset-y-0.5 min-w-1 rounded-sm', bar)}
                    style={{
                      left: position(from),
                      width: `${((to - from) / (end - start)) * 100}%`,
                    }}
                  />
                </span>
                <span className="text-xs text-muted-foreground">{label}</span>
              </li>
            )
          })}
        </ol>
        <div className={cn(ROW_CLASS, 'mt-2')} aria-hidden>
          <span />
          <span className="relative h-4 text-[11px] text-muted-foreground tabular-nums">
            {ticks.map((tick) => (
              <span
                key={tick}
                className="absolute -translate-x-1/2"
                style={{ left: position(tick) }}
              >
                {formatSimTime(tick)}
              </span>
            ))}
          </span>
          <span />
        </div>
      </CardContent>
    </Card>
  )
}
