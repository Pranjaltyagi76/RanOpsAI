import { useQuery } from '@tanstack/react-query'
import { ScanSearch } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { isDetecting } from '@/features/simulations/queries'
import { formatSimTime } from '@/lib/format'
import type { Detection, DetectorName } from '@/types/detection'
import type { SimulationRun } from '@/types/simulation'
import { detectionsQuery, useStartDetection } from './queries'
import { SeverityBadge } from './SeverityBadge'

const DETECTOR_LABEL: Record<DetectorName, string> = {
  stat: 'Statistical',
  iforest: 'Isolation Forest',
  gap: 'Data gap',
}

const HEAD_CLASS = 'px-4 py-3 text-left font-medium whitespace-nowrap'
const CELL_CLASS = 'px-4 py-2.5 align-top'

function DetectionTable({ detections }: { detections: Detection[] }) {
  return (
    <Card className="max-h-96 overflow-auto py-0">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-card text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
          <tr>
            <th className={HEAD_CLASS}>Time</th>
            <th className={HEAD_CLASS}>Severity</th>
            <th className={HEAD_CLASS}>Component</th>
            <th className={HEAD_CLASS}>Metric</th>
            <th className={HEAD_CLASS}>Detector</th>
            <th className={HEAD_CLASS}>What happened</th>
          </tr>
        </thead>
        <tbody>
          {detections.map((detection) => (
            <tr key={detection.id} className="border-b last:border-0 hover:bg-accent/40">
              <td className={`${CELL_CLASS} whitespace-nowrap tabular-nums`}>
                {formatSimTime(detection.started_at)}–{formatSimTime(detection.ended_at)}
              </td>
              <td className={CELL_CLASS}>
                <SeverityBadge severity={detection.severity} />
              </td>
              <td className={`${CELL_CLASS} whitespace-nowrap`}>
                <Link
                  to={{ search: `?component=${detection.component_key}` }}
                  replace
                  preventScrollReset
                  className="font-medium underline-offset-4 hover:underline"
                  aria-label={`Show charts of ${detection.component_key}`}
                  onClick={() =>
                    document.getElementById('telemetry')?.scrollIntoView({ behavior: 'smooth' })
                  }
                >
                  {detection.component_key}
                </Link>
              </td>
              <td className={`${CELL_CLASS} whitespace-nowrap`}>{detection.metric_label}</td>
              <td className={`${CELL_CLASS} whitespace-nowrap`}>
                {DETECTOR_LABEL[detection.detector]}
              </td>
              <td className={`${CELL_CLASS} min-w-72 text-muted-foreground`}>
                {detection.explanation}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function Results({ run }: { run: SimulationRun }) {
  const detections = useQuery(detectionsQuery(run))

  if (detections.isError)
    return <ErrorState error={detections.error} onRetry={() => void detections.refetch()} />
  if (detections.isPending) return <Loading label="Loading detections…" />

  const { items, total } = detections.data
  if (total === 0)
    return (
      <p className="text-sm text-muted-foreground">
        No anomalies found. All detectors ran and nothing looked unusual.
      </p>
    )
  return (
    <>
      <p className="text-sm text-muted-foreground">
        {total === 1 ? '1 detection' : `${total} detections`}
        {items.length < total && `, showing the first ${items.length}`}. One fault usually causes
        several. Pick a component to see it in the charts.
      </p>
      <DetectionTable detections={items} />
    </>
  )
}

/** Starts anomaly detection for a completed run and shows what it found. */
export function DetectionPanel({ run }: { run: SimulationRun }) {
  const start = useStartDetection(run.id)
  const waiting = isDetecting(run)
  const done = run.detection_status === 'completed'

  return (
    <section aria-label="Anomaly detection" className="space-y-3">
      <h2 className="text-lg font-semibold">Anomalies</h2>
      {done ? (
        <Results run={run} />
      ) : waiting ? (
        <Card className="py-0">
          <CardContent className="px-5">
            <Loading label="Looking for anomalies… The first time after a server start takes longer, because the model is trained first." />
          </CardContent>
        </Card>
      ) : (
        <Card className="py-5">
          <CardContent className="flex flex-wrap items-center justify-between gap-4 px-5">
            <p className="max-w-2xl text-sm text-muted-foreground">
              {run.detection_status === 'failed'
                ? 'The last detection did not finish. You can start it again.'
                : 'Three detectors search the telemetry of this run for unusual behaviour. They see only the data, not what was injected.'}
            </p>
            <Button disabled={start.isPending} onClick={() => start.mutate()}>
              <ScanSearch aria-hidden />
              {start.isPending ? 'Starting…' : 'Detect anomalies'}
            </Button>
          </CardContent>
        </Card>
      )}
      {start.isError && !waiting && !done && <ErrorState error={start.error} />}
    </section>
  )
}
