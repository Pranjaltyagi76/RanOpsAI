import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router'

import { SeverityBadge } from '@/features/detection/SeverityBadge'
import { formatSimTime } from '@/lib/format'
import type { Incident } from '@/types/incident'
import { IncidentStatusBadge } from './IncidentStatusBadge'

/** Incidents as links to their detail pages; belongs into a card without padding. */
export function IncidentLinks({ incidents }: { incidents: Incident[] }) {
  return (
    <ul>
      {incidents.map((incident) => (
        <li key={incident.id} className="border-b last:border-0">
          <Link
            to={`/incidents/${incident.id}`}
            className="flex items-center gap-3 px-4 py-3 text-sm outline-none hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1.5">
              <span className="text-muted-foreground tabular-nums">{incident.display_id}</span>
              <span className="font-medium">{incident.title}</span>
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1.5 sm:ml-auto">
                <span className="text-muted-foreground tabular-nums">
                  {formatSimTime(incident.started_at)}–{formatSimTime(incident.ended_at)}
                </span>
                <SeverityBadge severity={incident.severity} />
                <IncidentStatusBadge status={incident.status} />
              </span>
            </span>
            <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  )
}
