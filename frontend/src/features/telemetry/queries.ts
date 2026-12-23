import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { apiFetch } from '@/lib/api'
import type { Telemetry } from '@/types/simulation'

export interface TelemetryFilter {
  componentId: string
  /** Empty: every metric of the component. */
  metric: string
  from: string
  to: string
  /** Include the statistical detector's normal range. */
  bounds: boolean
}

export const telemetryQuery = (runId: string, filter: TelemetryFilter) =>
  queryOptions({
    queryKey: ['simulations', runId, 'telemetry', filter],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({
        component_id: filter.componentId,
        from: filter.from,
        to: filter.to,
        include_bounds: String(filter.bounds),
      })
      if (filter.metric) params.set('metric', filter.metric)
      return apiFetch<Telemetry>(`/api/v1/simulations/${runId}/telemetry?${params}`, { signal })
    },
    // A completed run never changes.
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })
