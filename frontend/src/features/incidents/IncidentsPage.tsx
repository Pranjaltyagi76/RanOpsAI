import { useQuery } from '@tanstack/react-query'
import { CircleAlert, SearchX } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { EmptyState } from '@/components/EmptyState'
import { ErrorState } from '@/components/ErrorState'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { SeverityBadge } from '@/features/detection/SeverityBadge'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime, formatSimTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { Incident } from '@/types/incident'
import { IncidentFilters } from './IncidentFilters'
import { IncidentStatusBadge } from './IncidentStatusBadge'
import { type IncidentFilter, incidentsQuery, PAGE_SIZE } from './queries'

const FILTER_KEYS = ['run_id', 'severity', 'status', 'component_key', 'from', 'to'] as const
const HEAD_CLASS = 'px-4 py-3 text-left font-medium'
const CELL_CLASS = 'px-4 py-3'
const LISTED_COMPONENTS = 2

function IncidentsTable({ incidents }: { incidents: Incident[] }) {
  return (
    <Card className="overflow-x-auto py-0">
      <table className="w-full text-sm whitespace-nowrap">
        <thead className="border-b text-xs text-muted-foreground">
          <tr>
            <th className={HEAD_CLASS}>Incident</th>
            <th className={HEAD_CLASS}>Severity</th>
            <th className={HEAD_CLASS}>Status</th>
            <th className={HEAD_CLASS}>Investigation</th>
            <th className={HEAD_CLASS}>Simulated time</th>
            <th className={HEAD_CLASS}>Components</th>
            <th className={HEAD_CLASS}>Simulation</th>
          </tr>
        </thead>
        <tbody>
          {incidents.map((incident) => {
            const { component_keys: keys } = incident
            const more = keys.length - LISTED_COMPONENTS
            return (
              <tr key={incident.id} className="border-b last:border-0 hover:bg-accent/40">
                <td className={cn(CELL_CLASS, 'min-w-52 whitespace-normal')}>
                  <Link
                    to={`/incidents/${incident.id}`}
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {incident.title}
                  </Link>
                  <span className="block text-xs text-muted-foreground tabular-nums">
                    {incident.display_id}
                  </span>
                </td>
                <td className={CELL_CLASS}>
                  <SeverityBadge severity={incident.severity} />
                </td>
                <td className={CELL_CLASS}>
                  <IncidentStatusBadge status={incident.status} />
                </td>
                <td className={cn(CELL_CLASS, 'min-w-40 whitespace-normal')}>
                  {incident.investigation?.headline ?? (
                    <span className="text-muted-foreground">Not investigated</span>
                  )}
                </td>
                <td className={cn(CELL_CLASS, 'tabular-nums')}>
                  {formatSimTime(incident.started_at)}–{formatSimTime(incident.ended_at)}
                </td>
                <td className={CELL_CLASS} title={keys.join(', ')}>
                  {keys.slice(0, LISTED_COMPONENTS).join(', ')}
                  {more > 0 && <span className="text-muted-foreground"> +{more}</span>}
                </td>
                <td className={cn(CELL_CLASS, 'min-w-32 whitespace-normal')}>
                  <Link
                    to={`/simulations/${incident.run_id}`}
                    className="underline-offset-4 hover:underline"
                  >
                    {formatDateTime(incident.run_created_at)}
                  </Link>
                  <span className="block text-xs text-muted-foreground">
                    {incident.topology_name}
                  </span>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </Card>
  )
}

export default function IncidentsPage() {
  const [params, setParams] = useSearchParams()
  const backendReady = useBackendReady()

  // The URL holds the filter, so a filtered list can be shared and survives going back.
  const filter: IncidentFilter = {}
  for (const key of FILTER_KEYS) filter[key] = params.get(key) ?? undefined
  const page = Math.max(0, Math.trunc(Number(params.get('page') ?? 1)) - 1 || 0)
  const incidents = useQuery({ ...incidentsQuery(filter, page), enabled: backendReady })
  const filtered = Object.values(filter).some(Boolean)

  const setParam = (changes: Record<string, string | undefined>) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous)
        next.delete('page') // a changed filter starts at the first page
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        return next
      },
      { replace: true },
    )

  return (
    <>
      <PageHeader
        title="Incidents"
        description="Detections that are close in time and in the network, grouped into one incident. From every simulation, newest first."
      />
      <div className="space-y-4">
        <IncidentFilters
          filter={filter}
          onChange={setParam}
          onClear={() => setParams({}, { replace: true })}
        />
        {filter.run_id && (
          <p className="text-sm text-muted-foreground">Showing one simulation only.</p>
        )}
        {incidents.isError ? (
          <ErrorState error={incidents.error} onRetry={() => void incidents.refetch()} />
        ) : incidents.isPending ? (
          <PageLoading label="Loading incidents…" />
        ) : incidents.data.total === 0 ? (
          filtered ? (
            <EmptyState
              icon={SearchX}
              title="No incident matches these filters"
              action={
                <Button variant="outline" onClick={() => setParams({}, { replace: true })}>
                  Clear filters
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={CircleAlert}
              title="No incidents yet"
              action={
                <Button asChild>
                  <Link to="/simulations/new">Start a simulation</Link>
                </Button>
              }
            >
              Incidents appear once you detect the anomalies of a simulation.
            </EmptyState>
          )
        ) : (
          <div
            aria-busy={incidents.isPlaceholderData}
            className={cn('space-y-4', incidents.isPlaceholderData && 'opacity-60')}
          >
            <IncidentsTable incidents={incidents.data.items} />
            {(page > 0 || incidents.data.total > PAGE_SIZE) && (
              <div className="flex items-center justify-end gap-3 text-sm">
                <span className="text-muted-foreground tabular-nums">
                  Page {page + 1} of {Math.ceil(incidents.data.total / PAGE_SIZE)}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page === 0}
                  onClick={() => setParam({ page: String(page) })}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={(page + 1) * PAGE_SIZE >= incidents.data.total}
                  onClick={() => setParam({ page: String(page + 2) })}
                >
                  Next
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </>
  )
}
