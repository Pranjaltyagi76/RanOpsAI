import { useQuery } from '@tanstack/react-query'
import { CircleCheck, TrendingDown } from 'lucide-react'
import { useState } from 'react'

import { ErrorState } from '@/components/ErrorState'
import { Field, Select } from '@/components/Field'
import { Loading } from '@/components/Loading'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { formatDateTime, formatNumber, formatShare } from '@/lib/format'
import type { Benchmark, Comparison, MetricChange, MetricKind } from '@/types/benchmark'
import { benchmarksQuery, comparisonQuery } from './queries'

const HEAD_CLASS = 'px-4 py-3 text-right font-medium first:text-left'
const CELL_CLASS = 'px-4 py-2.5 text-right tabular-nums'

function format(value: number | null, kind: MetricKind): string {
  if (value === null) return '–'
  if (kind === 'share') return formatShare(value)
  return kind === 'points' ? `${formatNumber(value)} min` : formatNumber(value)
}

function difference({ before, after, kind }: MetricChange): string {
  if (before === null || after === null) return '–'
  const delta = after - before
  if (Math.abs(delta) < 1e-9) return 'Same'
  const size = format(Math.abs(delta), kind)
  // The difference of two percentages is in percentage points.
  return `${delta > 0 ? '+' : '−'}${kind === 'share' ? size.replace('%', 'pp') : size}`
}

function tone({ before, after, higher_is_better }: MetricChange): string {
  if (before === null || after === null || Math.abs(after - before) < 1e-9)
    return 'text-muted-foreground'
  return after > before === higher_is_better ? 'text-success' : 'text-warning'
}

/** Compares with the suite's baseline, or with any other completed benchmark. */
export function ComparisonPanel({ benchmark }: { benchmark: Benchmark }) {
  const benchmarks = useQuery(benchmarksQuery)
  const [chosen, setChosen] = useState('')

  if (benchmarks.isError)
    return <ErrorState error={benchmarks.error} onRetry={() => void benchmarks.refetch()} />
  if (benchmarks.isPending) return <Loading label="Loading benchmarks…" />

  const others = benchmarks.data.items.filter(
    (item) => item.id !== benchmark.id && item.status === 'completed',
  )
  // The list starts with the newest one.
  const baseline = others.find((item) => item.is_baseline && item.suite === benchmark.suite)
  const against = others.find((item) => item.id === chosen) ?? baseline ?? others[0]
  if (!against)
    return (
      <p className="text-sm text-muted-foreground">
        There is no other completed benchmark to compare with yet.
      </p>
    )

  return (
    <>
      <Field label="Compare with" className="max-w-md">
        <Select value={against.id} onChange={(event) => setChosen(event.target.value)}>
          {others.map((item) => (
            <option key={item.id} value={item.id}>
              {item.suite}: {item.name}, {formatDateTime(item.created_at)}
              {item.is_baseline ? ' (baseline)' : ''}
            </option>
          ))}
        </Select>
      </Field>
      <Result benchmarkId={benchmark.id} againstId={against.id} />
    </>
  )
}

function Verdict({ comparison }: { comparison: Comparison }) {
  const regressions = comparison.changes.filter((change) => change.regression).length
  if (!comparison.comparable)
    return (
      <p className="text-sm text-muted-foreground">
        These two used other cases or other scoring rules. The numbers are shown side by side, but
        a difference does not mean better or worse.
      </p>
    )
  return regressions === 0 ? (
    <p className="flex items-center gap-2 text-sm">
      <CircleCheck className="size-4 shrink-0 text-success" aria-hidden />
      No regressions.
    </p>
  ) : (
    <p className="flex items-center gap-2 text-sm font-medium">
      <TrendingDown className="size-4 shrink-0 text-destructive" aria-hidden />
      {regressions === 1 ? '1 regression' : `${regressions} regressions`}
    </p>
  )
}

function Result({ benchmarkId, againstId }: { benchmarkId: string; againstId: string }) {
  const comparison = useQuery(comparisonQuery(benchmarkId, againstId))
  if (comparison.isError)
    return <ErrorState error={comparison.error} onRetry={() => void comparison.refetch()} />
  if (comparison.isPending) return <Loading label="Comparing…" />

  return (
    <>
      <Verdict comparison={comparison.data} />
      <Card className="overflow-x-auto py-0">
        <table className="w-full text-sm whitespace-nowrap">
          <thead className="border-b text-xs text-muted-foreground">
            <tr>
              <th className={HEAD_CLASS}>Metric</th>
              <th className={HEAD_CLASS}>Other</th>
              <th className={HEAD_CLASS}>This one</th>
              <th className={HEAD_CLASS}>Change</th>
            </tr>
          </thead>
          <tbody>
            {comparison.data.changes.map((change) => (
              <tr key={change.metric} className="border-b last:border-0">
                <th scope="row" className="px-4 py-2.5 text-left font-normal">
                  {change.label}
                  {change.regression && (
                    <Badge className="ml-2 bg-destructive/15 text-destructive">Regression</Badge>
                  )}
                </th>
                <td className={CELL_CLASS}>{format(change.before, change.kind)}</td>
                <td className={CELL_CLASS}>{format(change.after, change.kind)}</td>
                <td
                  className={`${CELL_CLASS} ${comparison.data.comparable ? tone(change) : 'text-muted-foreground'}`}
                >
                  {difference(change)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  )
}
