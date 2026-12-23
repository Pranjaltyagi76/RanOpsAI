import { useQuery } from '@tanstack/react-query'
import { useCallback } from 'react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { Card } from '@/components/ui/card'
import { SeverityBadge } from '@/features/detection/SeverityBadge'
import { LINK_STYLE, TYPE_STYLE } from '@/features/topology/presentation'
import { topologyGraphQuery } from '@/features/topology/queries'
import { TopologyCanvas } from '@/features/topology/TopologyCanvas'
import { formatSimTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { IncidentDetail } from '@/types/incident'
import type { SimulationRun } from '@/types/simulation'
import type { NetworkComponent } from '@/types/topology'

/** The affected components in the network, highlighted; selecting one shows its charts. */
export function AffectedNetwork({
  incident,
  run,
  selectedKey,
  onSelect,
}: {
  incident: IncidentDetail
  run: SimulationRun
  selectedKey: string
  onSelect: (componentKey: string) => void
}) {
  const graph = useQuery(topologyGraphQuery(incident.topology_id, run.id))
  const { component_keys: affected } = incident
  const matches = useCallback(
    (component: NetworkComponent) => affected.includes(component.component_key),
    [affected],
  )

  return (
    <section aria-labelledby="affected-heading" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id="affected-heading" className="text-lg font-semibold">
          Affected components
        </h2>
        <Link
          to={`/topology?topology=${run.topology_key}&run=${run.id}`}
          className="text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground"
        >
          Open in the topology explorer
        </Link>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Card className="h-130 overflow-hidden py-0">
          {graph.isError ? (
            <div className="p-4">
              <ErrorState error={graph.error} onRetry={() => void graph.refetch()} />
            </div>
          ) : graph.isPending ? (
            <div className="p-4">
              <Loading label="Loading topology…" />
            </div>
          ) : (
            <TopologyCanvas
              graph={graph.data}
              selectedId={
                graph.data.nodes.find((node) => node.component_key === selectedKey)?.id ?? null
              }
              matches={matches}
              onSelect={(component) => component && onSelect(component.component_key)}
            />
          )}
        </Card>
        <Card className="max-h-130 gap-0 self-start overflow-y-auto py-0">
          <ul>
            {incident.components.map((component) => {
              const active = component.component_key === selectedKey
              return (
                <li key={component.id} className="border-b last:border-0">
                  <button
                    type="button"
                    aria-pressed={active}
                    onClick={() => onSelect(component.component_key)}
                    className={cn(
                      'flex w-full cursor-pointer items-start justify-between gap-3 px-4 py-3 text-left text-sm outline-none hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset',
                      active && 'bg-accent',
                    )}
                  >
                    <span className="space-y-0.5">
                      <span className="block font-medium">{component.component_key}</span>
                      <span className="block text-xs text-muted-foreground">
                        {component.link_type
                          ? LINK_STYLE[component.link_type].label
                          : TYPE_STYLE[component.component_type].label}
                        {' · since '}
                        {formatSimTime(component.started_at)}
                        {' · '}
                        {component.detection_count === 1
                          ? '1 detection'
                          : `${component.detection_count} detections`}
                      </span>
                    </span>
                    <SeverityBadge severity={component.severity} />
                  </button>
                </li>
              )
            })}
          </ul>
        </Card>
      </div>
    </section>
  )
}
