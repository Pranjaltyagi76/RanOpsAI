import { useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime, formatDuration } from '@/lib/format'
import type { SimulationRun } from '@/types/simulation'
import { simulationsQuery } from './queries'
import { RunStatusBadge } from './RunStatusBadge'

const HEAD_CLASS = 'px-4 py-3 text-left font-medium'
const CELL_CLASS = 'px-4 py-3'

function RunsTable({ runs }: { runs: SimulationRun[] }) {
  return (
    <Card className="overflow-x-auto py-0">
      <table className="w-full text-sm whitespace-nowrap">
        <thead className="border-b text-xs text-muted-foreground">
          <tr>
            <th className={HEAD_CLASS}>Run</th>
            <th className={HEAD_CLASS}>Status</th>
            <th className={HEAD_CLASS}>Topology</th>
            <th className={HEAD_CLASS}>Length</th>
            <th className={HEAD_CLASS}>Seed</th>
            <th className={HEAD_CLASS}>Started</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id} className="border-b last:border-0 hover:bg-accent/40">
              <td className={CELL_CLASS}>
                <Link
                  to={`/simulations/${run.id}`}
                  className="font-medium underline-offset-4 hover:underline"
                >
                  {run.label}
                </Link>
              </td>
              <td className={CELL_CLASS}>
                <RunStatusBadge status={run.status} />
              </td>
              <td className={CELL_CLASS}>{run.topology_name}</td>
              <td className={CELL_CLASS}>{formatDuration(run.points, run.interval_seconds)}</td>
              <td className={`${CELL_CLASS} tabular-nums`}>{run.random_seed}</td>
              <td className={CELL_CLASS}>{formatDateTime(run.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

export default function SimulationsPage() {
  const backendReady = useBackendReady()
  const runs = useQuery({ ...simulationsQuery, enabled: backendReady })

  return (
    <>
      <PageHeader
        title="Simulations"
        description="Every run by every visitor. Runs are deleted automatically after a day."
        actions={
          <Button asChild>
            <Link to="/simulations/new">
              <Plus aria-hidden />
              New simulation
            </Link>
          </Button>
        }
      />
      {runs.isError ? (
        <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
      ) : runs.isPending ? (
        <Loading label={backendReady ? 'Loading runs…' : 'Waiting for the backend…'} />
      ) : runs.data.items.length === 0 ? (
        <p className="py-12 text-sm text-muted-foreground">
          No runs yet. Start one to generate telemetry for a whole network.
        </p>
      ) : (
        <RunsTable runs={runs.data.items} />
      )}
    </>
  )
}
