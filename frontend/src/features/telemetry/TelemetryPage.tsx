import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Field, Select } from '@/components/Field'
import { Loading } from '@/components/Loading'
import { PageHeader } from '@/components/PageHeader'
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
        <Loading label={backendReady ? 'Loading runs…' : 'Waiting for the backend…'} />
      ) : completed.length === 0 ? (
        <div className="space-y-4 py-12 text-sm text-muted-foreground">
          <p>No completed runs yet.</p>
          <Button asChild>
            <Link to="/simulations/new">Start a simulation</Link>
          </Button>
        </div>
      ) : (
        <RunPicker runs={completed} />
      )}
    </>
  )
}
