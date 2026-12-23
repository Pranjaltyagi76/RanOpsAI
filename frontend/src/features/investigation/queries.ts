import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { incidentQuery } from '@/features/incidents/queries'
import { apiFetch, apiPost } from '@/lib/api'
import type { Investigation } from '@/types/investigation'

export const investigationQuery = (incidentId: string) =>
  queryOptions({
    queryKey: ['investigations', incidentId],
    queryFn: ({ signal }) =>
      apiFetch<Investigation>(`/api/v1/incidents/${incidentId}/investigation`, { signal }),
  })

export function useInvestigate(incidentId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      apiPost<Investigation>(`/api/v1/incidents/${incidentId}/investigate`, { provider: 'demo' }),
    onSuccess: (investigation) => {
      queryClient.setQueryData(investigationQuery(incidentId).queryKey, investigation)
      void queryClient.invalidateQueries({ queryKey: ['incidents', 'list'] })
      // Keeps the button busy until the page knows about the result.
      return queryClient.invalidateQueries({ queryKey: incidentQuery(incidentId).queryKey })
    },
  })
}
