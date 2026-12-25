import { useQuery } from '@tanstack/react-query'
import { Gauge, Play } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { EmptyState } from '@/components/EmptyState'
import { ErrorState } from '@/components/ErrorState'
import { Field, Input, Select } from '@/components/Field'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { RunStatusBadge } from '@/features/simulations/RunStatusBadge'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime, formatShare, readable } from '@/lib/format'
import type { Benchmark, Suite } from '@/types/benchmark'
import { benchmarksQuery, isActive, suitesQuery, useStartBenchmark } from './queries'

const HEAD_CLASS = 'px-4 py-3 text-left font-medium'
const CELL_CLASS = 'px-4 py-3'

function StartForm({ suites, busy }: { suites: Suite[]; busy: boolean }) {
  const navigate = useNavigate()
  const start = useStartBenchmark()
  const [suiteName, setSuiteName] = useState(suites[0].name)
  const [threshold, setThreshold] = useState('4')
  const [persistence, setPersistence] = useState('3')
  const suite = suites.find((item) => item.name === suiteName) ?? suites[0]

  const submit = (event: FormEvent) => {
    event.preventDefault()
    start.mutate(
      { suite: suite.name, threshold: Number(threshold), persistence: Number(persistence) },
      { onSuccess: (benchmark) => void navigate(`/benchmarks/${benchmark.id}`) },
    )
  }

  return (
    <Card className="py-5">
      <CardContent className="space-y-4 px-5">
        <form onSubmit={submit} className="grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Suite">
            <Select value={suite.name} onChange={(event) => setSuiteName(event.target.value)}>
              {suites.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name} ({item.cases} cases)
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Alert threshold (2–20)">
            <Input
              type="number"
              required
              min={2}
              max={20}
              step={0.1}
              value={threshold}
              onChange={(event) => setThreshold(event.target.value)}
            />
          </Field>
          <Field label="Points in a row (1–30)">
            <Input
              type="number"
              required
              min={1}
              max={30}
              step={1}
              value={persistence}
              onChange={(event) => setPersistence(event.target.value)}
            />
          </Field>
          <Button type="submit" disabled={busy || start.isPending}>
            <Play aria-hidden />
            {start.isPending ? 'Starting…' : 'Run benchmark'}
          </Button>
        </form>
        <p className="max-w-3xl text-sm text-muted-foreground">
          {busy
            ? 'A benchmark is running. Only one runs at a time, and simulations wait until it is done.'
            : `${suite.scenario_ids.map(readable).join(', ')}: each on ${suite.topology_keys.length} networks with ${suite.seeds.length} seeds. Both settings belong to the statistical detector; 4 and 3 are the defaults. This can take a few minutes on free hosting.`}
        </p>
        {start.isError && <ErrorState error={start.error} />}
      </CardContent>
    </Card>
  )
}

function BenchmarksTable({ benchmarks }: { benchmarks: Benchmark[] }) {
  return (
    <Card className="overflow-x-auto py-0">
      <table className="w-full text-sm whitespace-nowrap">
        <thead className="border-b text-xs text-muted-foreground">
          <tr>
            <th className={HEAD_CLASS}>Benchmark</th>
            <th className={HEAD_CLASS}>Suite</th>
            <th className={HEAD_CLASS}>Status</th>
            <th className={HEAD_CLASS}>Root cause right</th>
            <th className={HEAD_CLASS}>Faults detected</th>
            <th className={HEAD_CLASS}>Detection precision</th>
            <th className={HEAD_CLASS}>Started</th>
          </tr>
        </thead>
        <tbody>
          {benchmarks.map((benchmark) => (
            <tr key={benchmark.id} className="border-b last:border-0 hover:bg-accent/40">
              <td className={CELL_CLASS}>
                <Link
                  to={`/benchmarks/${benchmark.id}`}
                  className="font-medium underline-offset-4 hover:underline"
                >
                  {benchmark.name}
                </Link>
                {benchmark.is_showcase && (
                  <Badge variant="secondary" className="ml-2">
                    Example
                  </Badge>
                )}
                {benchmark.is_baseline && (
                  <Badge variant="secondary" className="ml-2">
                    Baseline
                  </Badge>
                )}
              </td>
              <td className={CELL_CLASS}>{benchmark.suite}</td>
              <td className={CELL_CLASS}>
                <span className="flex items-center gap-2 tabular-nums">
                  <RunStatusBadge status={benchmark.status} />
                  {isActive(benchmark) && `${benchmark.completed_cases}/${benchmark.total_cases}`}
                </span>
              </td>
              {(['root_cause_top1', 'detection_recall', 'detection_precision'] as const).map(
                (metric) => (
                  <td key={metric} className={`${CELL_CLASS} tabular-nums`}>
                    {formatShare(benchmark.summary?.[metric] ?? null)}
                  </td>
                ),
              )}
              <td className={CELL_CLASS}>{formatDateTime(benchmark.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

export default function BenchmarksPage() {
  const backendReady = useBackendReady()
  const suites = useQuery({ ...suitesQuery, enabled: backendReady })
  const benchmarks = useQuery({ ...benchmarksQuery, enabled: backendReady })
  const failed = [suites, benchmarks].find((query) => query.isError)

  return (
    <>
      <PageHeader
        title="Benchmarks"
        description="The same faults every time, detected, diagnosed, and scored. Shows whether other settings or a new version do better or worse."
      />
      {failed?.error ? (
        <ErrorState error={failed.error} onRetry={() => void failed.refetch()} />
      ) : !suites.data || !benchmarks.data ? (
        <PageLoading label="Loading benchmarks…" />
      ) : (
        <div className="space-y-6">
          <StartForm suites={suites.data.items} busy={benchmarks.data.items.some(isActive)} />
          {benchmarks.data.items.length === 0 ? (
            <EmptyState icon={Gauge} title="No benchmarks yet">
              Run one with the default settings to see how good detection and diagnosis are.
            </EmptyState>
          ) : (
            <BenchmarksTable benchmarks={benchmarks.data.items} />
          )}
          <p className="text-xs text-muted-foreground">
            Synthetic data: these results say nothing about accuracy in real networks.
          </p>
        </div>
      )}
    </>
  )
}
