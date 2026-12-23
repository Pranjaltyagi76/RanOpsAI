import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { ApiError, apiFetch, apiPost } from '@/lib/api'
import type { Evaluation } from '@/types/evaluation'
import type { SimulationRun } from '@/types/simulation'

/** null: the run has not been evaluated yet. */
export const evaluationQuery = (run: SimulationRun) =>
  queryOptions({
    // Detecting again makes the scores out of date.
    queryKey: ['simulations', run.id, 'evaluation', run.detected_at],
    queryFn: async ({ signal }) => {
      try {
        return await apiFetch<Evaluation>(`/api/v1/simulations/${run.id}/evaluation`, { signal })
      } catch (error) {
        if (error instanceof ApiError && error.code === 'evaluation_not_found') return null
        throw error
      }
    },
  })

export function useEvaluate(run: SimulationRun) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiPost<Evaluation>(`/api/v1/simulations/${run.id}/evaluate`, {}),
    onSuccess: (evaluation) =>
      queryClient.setQueryData(evaluationQuery(run).queryKey, evaluation),
    // Somebody may have started detection again, which leaves other incidents to investigate.
    onError: () => queryClient.invalidateQueries({ queryKey: ['incidents', 'list'] }),
  })
}
