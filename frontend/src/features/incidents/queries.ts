import { keepPreviousData, queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { apiFetch, apiPatch } from '@/lib/api'
import type { Page } from '@/types/api'
import type { Incident, IncidentDetail, IncidentStatus } from '@/types/incident'

export const PAGE_SIZE = 20

/** Query parameters of `GET /incidents`; empty ones are left out. */
export type IncidentFilter = Partial<
  Record<'run_id' | 'severity' | 'status' | 'component_key' | 'from' | 'to', string>
>

export const incidentsQuery = (filter: IncidentFilter, page = 0) =>
  queryOptions({
    queryKey: ['incidents', 'list', filter, page],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(page * PAGE_SIZE),
      })
      for (const [key, value] of Object.entries(filter)) if (value) params.set(key, value)
      return apiFetch<Page<Incident>>(`/api/v1/incidents?${params}`, { signal })
    },
    placeholderData: keepPreviousData,
  })

export const incidentQuery = (incidentId: string) =>
  queryOptions({
    queryKey: ['incidents', incidentId],
    queryFn: ({ signal }) =>
      apiFetch<IncidentDetail>(`/api/v1/incidents/${incidentId}`, { signal }),
  })

export function useSetIncidentStatus(incidentId: string) {
  const queryClient = useQueryClient()
  const { queryKey } = incidentQuery(incidentId)
  return useMutation({
    mutationFn: (status: IncidentStatus) =>
      apiPatch<IncidentDetail>(`/api/v1/incidents/${incidentId}`, { status }),
    onSuccess: (incident) => {
      queryClient.setQueryData(queryKey, incident)
      void queryClient.invalidateQueries({ queryKey: ['incidents', 'list'] })
      // Component statuses follow the run's unresolved incidents.
      void queryClient.invalidateQueries({
        queryKey: ['topologies', incident.topology_id, 'graph', incident.run_id],
      })
    },
    // Somebody else may have changed it first: show the current state.
    onError: () => queryClient.invalidateQueries({ queryKey }),
  })
}
