import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { apiFetch, apiPost } from '@/lib/api'
import type { Page } from '@/types/api'
import type { JobStatus, MysteryCreate, SimulationCreate, SimulationRun } from '@/types/simulation'

const POLL_MS = 1_500

const isUnfinished = (status: JobStatus | null) => status === 'queued' || status === 'running'

export const isActive = (run: SimulationRun) => isUnfinished(run.status)
export const isDetecting = (run: SimulationRun) => isUnfinished(run.detection_status)

// Both queries poll only while a job is unfinished, so an idle page lets the database sleep.
export const simulationsQuery = queryOptions({
  queryKey: ['simulations', 'list'],
  queryFn: ({ signal }) =>
    apiFetch<Page<SimulationRun>>('/api/v1/simulations?limit=100', { signal }),
  refetchInterval: ({ state }) => (state.data?.items.some(isActive) ? POLL_MS : false),
})

export const simulationQuery = (runId: string) =>
  queryOptions({
    queryKey: ['simulations', runId],
    queryFn: ({ signal }) => apiFetch<SimulationRun>(`/api/v1/simulations/${runId}`, { signal }),
    refetchInterval: ({ state }) =>
      state.data && (isActive(state.data) || isDetecting(state.data)) ? POLL_MS : false,
  })

export function useStartSimulation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: SimulationCreate | MysteryCreate) =>
      apiPost<SimulationRun>('/api/v1/simulations', body),
    onSuccess: (run) => {
      queryClient.setQueryData(simulationQuery(run.id).queryKey, run)
      return queryClient.invalidateQueries({ queryKey: simulationsQuery.queryKey })
    },
  })
}
