import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { incidentQuery } from '@/features/incidents/queries'
import { apiFetch, apiPost } from '@/lib/api'
import type { AiStatus } from '@/types/ai'
import type { Investigation } from '@/types/investigation'

/** The server gives the AI three tries of 12 s before the rules take over. */
const AI_TIMEOUT_MS = 60_000

export const aiStatusQuery = queryOptions({
  queryKey: ['ai'],
  queryFn: ({ signal }) => apiFetch<AiStatus>('/api/v1/ai', { signal }),
})

export const investigationQuery = (incidentId: string) =>
  queryOptions({
    queryKey: ['investigations', incidentId],
    queryFn: ({ signal }) =>
      apiFetch<Investigation>(`/api/v1/incidents/${incidentId}/investigation`, { signal }),
  })

export function useInvestigate(incidentId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (provider: 'demo' | 'llm') =>
      apiPost<Investigation>(
        `/api/v1/incidents/${incidentId}/investigate`,
        { provider },
        provider === 'llm' ? { timeoutMs: AI_TIMEOUT_MS } : undefined,
      ),
    onSuccess: (investigation, provider) => {
      if (provider === 'llm')
        void queryClient.invalidateQueries({ queryKey: aiStatusQuery.queryKey })
      queryClient.setQueryData(investigationQuery(incidentId).queryKey, investigation)
      void queryClient.invalidateQueries({ queryKey: ['incidents', 'list'] })
      // Keeps the button busy until the page knows about the result.
      return queryClient.invalidateQueries({ queryKey: incidentQuery(incidentId).queryKey })
    },
  })
}
