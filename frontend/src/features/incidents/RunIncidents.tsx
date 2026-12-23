import { useQuery } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { Card } from '@/components/ui/card'
import { SeverityBadge } from '@/features/detection/SeverityBadge'
import { formatSimTime } from '@/lib/format'
import { IncidentStatusBadge } from './IncidentStatusBadge'
import { incidentsQuery } from './queries'

/** The incidents of one run, as links to their detail pages. */
export function RunIncidents({ runId }: { runId: string }) {
  const incidents = useQuery(incidentsQuery({ run_id: runId }))

  if (incidents.isError)
    return <ErrorState error={incidents.error} onRetry={() => void incidents.refetch()} />
  if (incidents.isPending) return <Loading label="Loading incidents…" />

  const { items, total } = incidents.data
  if (total === 0) return null
  return (
    <>
      <p className="text-sm text-muted-foreground">
        Detections that belong together form {total === 1 ? 'one incident' : `${total} incidents`}.
        Open {total === 1 ? 'it' : 'one'} to see its timeline and evidence.
      </p>
      <Card className="gap-0 py-0">
        <ul>
          {items.map((incident) => (
            <li key={incident.id} className="border-b last:border-0">
              <Link
                to={`/incidents/${incident.id}`}
                className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-3 text-sm outline-none hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span className="text-muted-foreground tabular-nums">{incident.display_id}</span>
                <span className="font-medium">{incident.title}</span>
                <span className="ml-auto flex items-center gap-3">
                  <span className="text-muted-foreground tabular-nums">
                    {formatSimTime(incident.started_at)}–{formatSimTime(incident.ended_at)}
                  </span>
                  <SeverityBadge severity={incident.severity} />
                  <IncidentStatusBadge status={incident.status} />
                  <ChevronRight className="size-4 text-muted-foreground" aria-hidden />
                </span>
              </Link>
            </li>
          ))}
        </ul>
        {items.length < total && (
          <Link
            to={`/incidents?run_id=${runId}`}
            className="border-t px-4 py-3 text-sm font-medium underline-offset-4 hover:underline"
          >
            Show all {total}
          </Link>
        )}
      </Card>
    </>
  )
}
