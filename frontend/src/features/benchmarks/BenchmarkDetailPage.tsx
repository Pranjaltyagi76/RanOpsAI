import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useParams } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Fact } from '@/components/Fact'
import { PageError } from '@/components/PageError'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { ReportLink } from '@/components/ReportLink'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { RunStatusBadge } from '@/features/simulations/RunStatusBadge'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime } from '@/lib/format'
import type { BenchmarkDetail } from '@/types/benchmark'
import { CasesTable } from './CasesTable'
import { ComparisonPanel } from './ComparisonPanel'
import { benchmarkQuery, isActive } from './queries'
import { SummaryTable } from './SummaryTable'

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={`${id}-heading`} className="space-y-3">
      <h2 id={`${id}-heading`} className="text-lg font-semibold">
        {title}
      </h2>
      {children}
    </section>
  )
}

function Progress({ benchmark }: { benchmark: BenchmarkDetail }) {
  const { completed_cases: done, total_cases: total } = benchmark
  return (
    <Card className="py-5">
      <CardContent className="space-y-3 px-5 text-sm">
        <p role="status">
          {benchmark.status === 'queued'
            ? 'Waiting for the job ahead to finish…'
            : `${done} of ${total} cases done. The first one takes longer, because the model is trained first.`}
        </p>
        <div
          role="progressbar"
          aria-label="Cases done"
          aria-valuenow={done}
          aria-valuemin={0}
          aria-valuemax={total}
          className="h-2 overflow-hidden rounded-full bg-secondary"
        >
          <div
            className="h-full rounded-full bg-primary transition-[width]"
            style={{ width: `${(done / total) * 100}%` }}
          />
        </div>
      </CardContent>
    </Card>
  )
}

function Facts({ benchmark }: { benchmark: BenchmarkDetail }) {
  const { configuration } = benchmark
  return (
    <Card className="py-5">
      <CardContent className="space-y-4 px-5">
        <dl className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          <Fact label="Started">{formatDateTime(benchmark.created_at)}</Fact>
          <Fact label="Simulator">{configuration.simulator_version}</Fact>
          <Fact label="Detectors">
            {Object.values(configuration.detectors)
              .map((detector) => detector.version)
              .join(', ')}
          </Fact>
          <Fact label="Investigator">{configuration.agent_version}</Fact>
          <Fact label="Scoring">{configuration.scoring_version}</Fact>
          <Fact label="Code version">
            {configuration.commit ? configuration.commit.slice(0, 7) : 'Not recorded'}
          </Fact>
        </dl>
        <details className="text-sm">
          <summary className="w-fit cursor-pointer text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring">
            All settings
          </summary>
          <pre className="mt-3 max-h-80 overflow-auto rounded-md border p-3 text-xs">
            {JSON.stringify(configuration, null, 2)}
          </pre>
        </details>
      </CardContent>
    </Card>
  )
}

export default function BenchmarkDetailPage() {
  const { benchmarkId = '' } = useParams()
  const backendReady = useBackendReady()
  const query = useQuery({ ...benchmarkQuery(benchmarkId), enabled: backendReady })

  if (query.isError)
    return (
      <PageError
        error={query.error}
        onRetry={() => void query.refetch()}
        back={{ to: '/benchmarks', label: 'All benchmarks' }}
      />
    )
  if (query.isPending)
    return <PageLoading label="Loading benchmark…" />

  const benchmark = query.data
  return (
    <>
      <PageHeader
        title={`${benchmark.suite}: ${benchmark.name.toLowerCase()}`}
        description="Every case is generated again from its seed, detected, diagnosed, and scored against the truth."
        actions={
          <span className="flex flex-wrap items-center gap-2">
            {benchmark.is_showcase && <Badge variant="secondary">Example</Badge>}
            {benchmark.is_baseline && <Badge variant="secondary">Baseline</Badge>}
            <RunStatusBadge status={benchmark.status} />
            {benchmark.status === 'completed' && (
              <ReportLink kind="benchmarks" id={benchmark.id} />
            )}
          </span>
        }
      />
      <div className="space-y-8">
        <Facts benchmark={benchmark} />
        {isActive(benchmark) && <Progress benchmark={benchmark} />}
        {benchmark.status === 'failed' && (
          <ErrorState error={new Error(benchmark.error ?? 'The benchmark failed.')} />
        )}
        {benchmark.summary && (
          <>
            <Section id="results" title="Results">
              <SummaryTable overall={benchmark.summary} scenarios={benchmark.scenarios} />
            </Section>
            <Section id="comparison" title="Comparison">
              <ComparisonPanel benchmark={benchmark} />
            </Section>
          </>
        )}
        {benchmark.cases.length > 0 && (
          <Section id="cases" title="Cases">
            <CasesTable cases={benchmark.cases} />
          </Section>
        )}
      </div>
    </>
  )
}
