import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { Card } from '@/components/ui/card'
import { IncidentLinks } from './IncidentLinks'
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
        <IncidentLinks incidents={items} />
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
