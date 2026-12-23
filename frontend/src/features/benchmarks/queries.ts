import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { apiFetch, apiPost } from '@/lib/api'
import type { Page } from '@/types/api'
import type {
  Benchmark,
  BenchmarkDetail,
  BenchmarkStart,
  Comparison,
  Suite,
} from '@/types/benchmark'

const URL = '/api/v1/benchmarks'
const POLL_MS = 2_000

export const isActive = (benchmark: Benchmark) =>
  benchmark.status === 'queued' || benchmark.status === 'running'

export const suitesQuery = queryOptions({
  queryKey: ['benchmarks', 'suites'],
  queryFn: ({ signal }) => apiFetch<{ items: Suite[] }>(`${URL}/suites`, { signal }),
  // Suites change only with a new version of the backend.
  staleTime: Infinity,
})

// Both queries poll only while a benchmark is unfinished, so an idle page lets the database sleep.
export const benchmarksQuery = queryOptions({
  queryKey: ['benchmarks', 'list'],
  queryFn: ({ signal }) => apiFetch<Page<Benchmark>>(`${URL}?limit=100`, { signal }),
  refetchInterval: ({ state }) => (state.data?.items.some(isActive) ? POLL_MS : false),
})

export const benchmarkQuery = (id: string) =>
  queryOptions({
    queryKey: ['benchmarks', id],
    queryFn: ({ signal }) => apiFetch<BenchmarkDetail>(`${URL}/${id}`, { signal }),
    refetchInterval: ({ state }) => (state.data && isActive(state.data) ? POLL_MS : false),
  })

export const comparisonQuery = (id: string, against: string) =>
  queryOptions({
    queryKey: ['benchmarks', id, 'compare', against],
    queryFn: ({ signal }) =>
      apiFetch<Comparison>(`${URL}/${id}/compare?against=${against}`, { signal }),
    // Completed benchmarks never change.
    staleTime: Infinity,
  })

export function useStartBenchmark() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: BenchmarkStart) => apiPost<Benchmark>(URL, body),
    // After an error too: another visitor may have started one.
    onSettled: () => queryClient.invalidateQueries({ queryKey: benchmarksQuery.queryKey }),
  })
}
