import { useQuery } from '@tanstack/react-query'
import { ScanSearch } from 'lucide-react'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { RunIncidents } from '@/features/incidents/RunIncidents'
import { isDetecting } from '@/features/simulations/queries'
import type { SimulationRun } from '@/types/simulation'
import { DetectionTable } from './DetectionTable'
import { detectionsQuery, useStartDetection } from './queries'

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
      <RunIncidents runId={run.id} />
      <h3 className="pt-2 text-sm font-semibold">Detections</h3>
      <p className="text-sm text-muted-foreground">
        {total === 1 ? '1 detection' : `${total} detections`}
        {items.length < total && `, showing the first ${items.length}`}. Pick a component to see
        it in the charts.
      </p>
      <DetectionTable detections={items} showIncident />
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
