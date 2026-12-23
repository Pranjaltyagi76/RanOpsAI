import { useQuery } from '@tanstack/react-query'
import { ChartLine } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { EmptyState } from '@/components/EmptyState'
import { ErrorState } from '@/components/ErrorState'
import { Field, Select } from '@/components/Field'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { Button } from '@/components/ui/button'
import { simulationsQuery } from '@/features/simulations/queries'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime } from '@/lib/format'
import type { SimulationRun } from '@/types/simulation'
import { TelemetryExplorer } from './TelemetryExplorer'

function RunPicker({ runs }: { runs: SimulationRun[] }) {
  const [params, setParams] = useSearchParams()
  const run = runs.find((item) => item.id === params.get('run')) ?? runs[0]

  return (
    <div className="space-y-6">
      <Field label="Run" className="max-w-xl">
        <Select
          value={run.id}
          onChange={(event) => setParams({ run: event.target.value }, { replace: true })}
        >
          {runs.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label} · {item.topology_name} · seed {item.random_seed} ·{' '}
              {formatDateTime(item.created_at)}
            </option>
          ))}
        </Select>
      </Field>
      <TelemetryExplorer run={run} />
    </div>
  )
}

export default function TelemetryPage() {
  const backendReady = useBackendReady()
  const runs = useQuery({ ...simulationsQuery, enabled: backendReady })
  const completed = runs.data?.items.filter((run) => run.status === 'completed') ?? []

  return (
    <>
      <PageHeader
        title="Telemetry explorer"
        description="Time series for any component of a completed simulation run."
      />
      {runs.isError ? (
        <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
      ) : runs.isPending ? (
        <PageLoading label="Loading runs…" />
      ) : completed.length === 0 ? (
        <EmptyState
          icon={ChartLine}
          title="No completed runs yet"
          action={
            <Button asChild>
              <Link to="/simulations/new">Start a simulation</Link>
            </Button>
          }
        >
          Its telemetry appears here as soon as the run is done.
        </EmptyState>
      ) : (
        <RunPicker runs={completed} />
      )}
    </>
  )
}
