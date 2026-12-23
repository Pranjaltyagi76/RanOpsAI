import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Fact } from '@/components/Fact'
import { Loading } from '@/components/Loading'
import { PageError } from '@/components/PageError'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { Card, CardContent } from '@/components/ui/card'
import { DetectionPanel } from '@/features/detection/DetectionPanel'
import { EvaluationSection } from '@/features/evaluation/EvaluationSection'
import { TelemetryExplorer } from '@/features/telemetry/TelemetryExplorer'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime, formatDuration } from '@/lib/format'
import type { SimulationRun } from '@/types/simulation'
import { isActive, simulationQuery } from './queries'
import { RunStatusBadge } from './RunStatusBadge'

function RunFacts({ run }: { run: SimulationRun }) {
  // Only after detection does the run say anything about the state of the network.
  const state = run.detection_status === 'completed' ? `&run=${run.id}` : ''
  return (
    <Card className="py-5">
      <CardContent className="px-5">
        <dl className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          <Fact label="Topology">
            <Link
              to={`/topology?topology=${run.topology_key}${state}`}
              className="underline-offset-4 hover:underline"
            >
              {run.topology_name}
            </Link>
          </Fact>
          <Fact label="Simulated length">{formatDuration(run.points, run.interval_seconds)}</Fact>
          <Fact label="Seed">
            <span className="tabular-nums">{run.random_seed}</span>
          </Fact>
          <Fact label="Simulator">{run.simulator_version}</Fact>
          <Fact label="Started">{formatDateTime(run.created_at)}</Fact>
          <Fact label="Deleted after">
            {run.expires_at ? formatDateTime(run.expires_at) : 'Never'}
          </Fact>
        </dl>
      </CardContent>
    </Card>
  )
}

export default function SimulationDetailPage() {
  const { runId = '' } = useParams()
  const backendReady = useBackendReady()
  const run = useQuery({ ...simulationQuery(runId), enabled: backendReady })

  if (run.isError)
    return (
      <PageError
        error={run.error}
        onRetry={() => void run.refetch()}
        back={{ to: '/simulations', label: 'All simulations' }}
      />
    )
  if (run.isPending)
    return <PageLoading label="Loading run…" />

  return (
    <>
      <PageHeader
        title={run.data.label}
        description="Synthetic telemetry for every component of the network."
        actions={<RunStatusBadge status={run.data.status} />}
      />
      <div className="space-y-6">
        <RunFacts run={run.data} />
        {isActive(run.data) && (
          <Loading
            label={
              run.data.status === 'queued'
                ? 'Waiting for the job ahead to finish…'
                : 'Generating telemetry…'
            }
          />
        )}
        {run.data.status === 'failed' && (
          <ErrorState error={new Error(run.data.error ?? 'The simulation failed.')} />
        )}
        {run.data.status === 'completed' && (
          <>
            <DetectionPanel run={run.data} />
            {run.data.detection_status === 'completed' && <EvaluationSection run={run.data} />}
            <TelemetryExplorer run={run.data} />
          </>
        )}
      </div>
    </>
  )
}
