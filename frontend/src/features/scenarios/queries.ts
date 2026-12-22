import { queryOptions } from '@tanstack/react-query'

import { apiFetch } from '@/lib/api'
import type { Scenario } from '@/types/scenario'

export const scenariosQuery = queryOptions({
  queryKey: ['scenarios'],
  queryFn: ({ signal }) => apiFetch<{ items: Scenario[] }>('/api/v1/scenarios', { signal }),
  // Scenarios change only when the database is re-seeded.
  staleTime: Infinity,
})
