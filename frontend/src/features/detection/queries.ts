import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { simulationQuery } from '@/features/simulations/queries'
import { apiFetch, apiPost } from '@/lib/api'
import type { Page } from '@/types/api'
import type { Detection } from '@/types/detection'
import type { SimulationRun } from '@/types/simulation'

export const detectionsQuery = (run: SimulationRun, componentId?: string) =>
  queryOptions({
    // Results only change when detection runs again, which also changes `detected_at`.
    queryKey: ['simulations', run.id, 'detections', run.detected_at, componentId ?? 'all'],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({ limit: '100' })
      if (componentId) params.set('component_id', componentId)
      return apiFetch<Page<Detection>>(`/api/v1/simulations/${run.id}/detections?${params}`, {
        signal,
      })
    },
    staleTime: Infinity,
  })

export function useStartDetection(runId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      apiPost<Pick<SimulationRun, 'detection_status'>>(`/api/v1/simulations/${runId}/detect`, {}),
    onSuccess: (status) =>
      queryClient.setQueryData(
        simulationQuery(runId).queryKey,
        (run) => run && { ...run, ...status },
      ),
    // Another visitor may have started it already: show the current state either way.
    onError: () => queryClient.invalidateQueries({ queryKey: simulationQuery(runId).queryKey }),
  })
}
