import { useQuery } from '@tanstack/react-query'
import { LoaderCircle } from 'lucide-react'
import { useCallback, useState } from 'react'
import { useSearchParams } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import type { NetworkComponent, TopologySummary } from '@/types/topology'
import { ComponentDetails } from './ComponentDetails'
import { matchesFilter, NO_FILTER, type TopologyFilter } from './filter'
import { topologiesQuery, topologyGraphQuery } from './queries'
import { TopologyCanvas } from './TopologyCanvas'
import { TopologyFilters } from './TopologyFilters'
import { TopologyLegend } from './TopologyLegend'

function Loading({ label }: { label: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-12 text-sm text-muted-foreground">
      <LoaderCircle className="size-4 animate-spin" aria-hidden />
      {label}
    </p>
  )
}

function TopologyExplorer({ topology }: { topology: TopologySummary }) {
  const [params, setParams] = useSearchParams()
  const [filter, setFilter] = useState<TopologyFilter>(NO_FILTER)
  const graph = useQuery(topologyGraphQuery(topology.id))

  const matches = useCallback(
    (component: NetworkComponent) => matchesFilter(filter, component),
    [filter],
  )

  const select = (componentKey: string | null) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous)
        if (componentKey) next.set('component', componentKey)
        else next.delete('component')
        return next
      },
      { replace: true },
    )

  if (graph.isPending) return <Loading label="Loading topology…" />
  if (graph.isError)
    return <ErrorState error={graph.error} onRetry={() => void graph.refetch()} />

  const selectedKey = params.get('component')
  const selected = graph.data.nodes.find((node) => node.component_key === selectedKey) ?? null

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">{topology.description}</p>
      <TopologyFilters components={graph.data.nodes} filter={filter} onChange={setFilter} />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Card className="h-[70vh] min-h-105 overflow-hidden py-0">
          <TopologyCanvas
            graph={graph.data}
            selectedId={selected?.id ?? null}
            matches={matches}
            onSelect={(component) => select(component?.component_key ?? null)}
          />
        </Card>
        <Card className="self-start py-5">
          <CardContent className="px-5">
            {selected ? (
              <ComponentDetails
                component={selected}
                onSelect={select}
                onClose={() => select(null)}
              />
            ) : (
              <div className="space-y-5">
                <p className="text-sm">
                  Select a component to see its details and what depends on it.
                </p>
                <TopologyLegend />
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

export default function TopologyPage() {
  const [params, setParams] = useSearchParams()
  const backendReady = useBackendReady()
  const topologies = useQuery({ ...topologiesQuery, enabled: backendReady })

  const items = topologies.data?.items ?? []
  const current = items.find((item) => item.key === params.get('topology')) ?? items[0]

  return (
    <>
      <PageHeader
        title="Network topology"
        description="The simulated RAN, from the 5G core at the top down to the user groups."
        actions={
          items.length > 0 && (
            <div role="group" aria-label="Topology" className="flex gap-2">
              {items.map((item) => (
                <Button
                  key={item.id}
                  size="sm"
                  variant={item.id === current?.id ? 'default' : 'outline'}
                  aria-pressed={item.id === current?.id}
                  onClick={() => setParams({ topology: item.key }, { replace: true })}
                >
                  {item.name} ({item.component_count})
                </Button>
              ))}
            </div>
          )
        }
      />

      {topologies.isError ? (
        <ErrorState error={topologies.error} onRetry={() => void topologies.refetch()} />
      ) : topologies.isPending ? (
        <Loading label={backendReady ? 'Loading topologies…' : 'Waiting for the backend…'} />
      ) : current ? (
        <TopologyExplorer key={current.id} topology={current} />
      ) : (
        <p className="py-12 text-sm text-muted-foreground">
          No topologies yet. Seed the database with <code>python -m scripts.seed</code>.
        </p>
      )}
    </>
  )
}
