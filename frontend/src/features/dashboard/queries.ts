import { queryOptions } from '@tanstack/react-query'

import { apiFetch } from '@/lib/api'
import type { Dashboard } from '@/types/dashboard'

export const dashboardQuery = queryOptions({
  queryKey: ['dashboard'],
  queryFn: ({ signal }) => apiFetch<Dashboard>('/api/v1/dashboard', { signal }),
  // Other pages change these numbers, so every visit asks again. An open page does not: no
  // polling, so that the database can sleep.
  staleTime: 0,
})
