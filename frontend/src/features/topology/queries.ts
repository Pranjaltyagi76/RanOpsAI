import { queryOptions } from '@tanstack/react-query'

import { apiFetch } from '@/lib/api'
import type { Page } from '@/types/api'
import type { ComponentDetail, TopologyGraph, TopologySummary } from '@/types/topology'

// Topologies change only when the database is re-seeded, so refetching would just wake Neon.
const staleTime = Infinity

export const topologiesQuery = queryOptions({
  queryKey: ['topologies'],
  queryFn: ({ signal }) => apiFetch<Page<TopologySummary>>('/api/v1/topologies', { signal }),
  staleTime,
})

/** With a run, components carry the status they have in that run; otherwise all are normal. */
export const topologyGraphQuery = (topologyId: string, runId?: string) =>
  queryOptions({
    queryKey: ['topologies', topologyId, 'graph', runId ?? null],
    queryFn: ({ signal }) =>
      apiFetch<TopologyGraph>(
        `/api/v1/topologies/${topologyId}/graph${runId ? `?run_id=${runId}` : ''}`,
        { signal },
      ),
    // The status changes when somebody works on the run's incidents.
    staleTime: runId ? 0 : staleTime,
  })

export const componentQuery = (componentId: string) =>
  queryOptions({
    queryKey: ['components', componentId],
    queryFn: ({ signal }) =>
      apiFetch<ComponentDetail>(`/api/v1/components/${componentId}`, { signal }),
    staleTime,
  })
