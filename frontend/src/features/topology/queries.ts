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

export const topologyGraphQuery = (topologyId: string) =>
  queryOptions({
    queryKey: ['topologies', topologyId, 'graph'],
    queryFn: ({ signal }) =>
      apiFetch<TopologyGraph>(`/api/v1/topologies/${topologyId}/graph`, { signal }),
    staleTime,
  })

export const componentQuery = (componentId: string) =>
  queryOptions({
    queryKey: ['components', componentId],
    queryFn: ({ signal }) =>
      apiFetch<ComponentDetail>(`/api/v1/components/${componentId}`, { signal }),
    staleTime,
  })
