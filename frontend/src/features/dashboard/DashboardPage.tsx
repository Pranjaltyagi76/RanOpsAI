import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowRight, CircleCheck, Plus, Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { EmptyState } from '@/components/EmptyState'
import { ErrorState } from '@/components/ErrorState'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { IncidentLinks } from '@/features/incidents/IncidentLinks'
import { RunStatusBadge } from '@/features/simulations/RunStatusBadge'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime, formatNumber } from '@/lib/format'
import type { Dashboard, Showcase } from '@/types/dashboard'
import type { SimulationRun } from '@/types/simulation'
import { dashboardQuery } from './queries'

const WORKFLOW = [
  ['Simulate', 'A small 5G / Open RAN network produces repeatable synthetic telemetry.'],
  ['Inject', 'A controlled fault, or a secret Mystery incident, changes the telemetry.'],
  ['Detect', 'Four detectors look for jumps, slow drifts, odd combinations, and missing data.'],
  ['Group', 'Detections that are close in time and in the network become one incident.'],
  ['Investigate', 'Fixed rules look for the cause and show their evidence, or say they are not sure.'],
  ['Evaluate', 'The diagnosis is scored against the truth, which it never saw.'],
] as const

const measure = (value: number | null, unit: string) =>
  value === null ? 'No data' : `${formatNumber(Number(value.toFixed(2)))} ${unit}`

function Metric({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <Card className="gap-1 px-4 py-4">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-2xl font-semibold tracking-tight tabular-nums">{value}</dd>
      <dd className="text-xs text-muted-foreground">{note}</dd>
    </Card>
  )
}

function Metrics({ data }: { data: Dashboard }) {
  const { network } = data
  return (
    <section aria-labelledby="metrics-heading" className="space-y-3">
      <h2 id="metrics-heading" className="sr-only">
        Key numbers
      </h2>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 md:gap-4 xl:grid-cols-6">
        <Metric label="Simulations" value={formatNumber(data.simulations)} note="By all visitors" />
        <Metric
          label="Active incidents"
          value={formatNumber(data.unresolved_incidents)}
          note="Not resolved yet"
        />
        <Metric label="Anomalies" value={formatNumber(data.anomalies)} note="In all simulations" />
        {network && (
          <>
            <Metric
              label="Availability"
              value={measure(network.availability_pct, '%')}
              note="All components"
            />
            <Metric
              label="Latency"
              value={measure(network.latency_ms, 'ms')}
              note="As users see it"
            />
            <Metric
              label="Packet loss"
              value={measure(network.packet_loss_pct, '%')}
              note="As users see it"
            />
          </>
        )}
      </dl>
      {network && (
        <p className="text-xs text-muted-foreground">
          Synthetic data. Availability, latency, and packet loss are averages over the whole{' '}
          <Link
            to={`/simulations/${network.run.id}`}
            className="underline underline-offset-4 hover:text-foreground"
          >
            newest completed simulation
          </Link>
          .
        </p>
      )}
    </section>
  )
}

function Panel({
  id,
  title,
  link,
  children,
}: {
  id: string
  title: string
  link: { to: string; label: string }
  children: ReactNode
}) {
  return (
    <section aria-labelledby={`${id}-heading`} className="min-w-0 space-y-3">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id={`${id}-heading`} className="text-lg font-semibold">
          {title}
        </h2>
        <Link
          to={link.to}
          className="shrink-0 text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground"
        >
          {link.label}
        </Link>
      </div>
      {children}
    </section>
  )
}

function LatestRuns({ runs }: { runs: SimulationRun[] }) {
  return (
    <Card className="gap-0 py-0">
      <ul>
        {runs.map((run) => (
          <li key={run.id} className="border-b last:border-0">
            <Link
              to={`/simulations/${run.id}`}
              className="flex items-center justify-between gap-3 px-4 py-3 text-sm outline-none hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="min-w-0">
                <span className="block font-medium">{run.label}</span>
                <span className="block text-xs text-muted-foreground">
                  {run.topology_name}, {formatDateTime(run.created_at)}
                </span>
              </span>
              <RunStatusBadge status={run.status} />
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  )
}

/** What a first-time visitor sees at once, before running anything (RANOps_AI_PROJECT.md §14). */
function ShowcaseCard({ showcase }: { showcase: Showcase }) {
  const { run, incident, benchmark_id: benchmarkId } = showcase
  const linkClass =
    'inline-flex items-center gap-1 font-medium text-foreground underline underline-offset-4'
  return (
    <section aria-labelledby="showcase-heading">
      <Card className="border-primary/40 bg-primary/5 py-5">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 px-5">
          <div className="max-w-2xl space-y-1">
            <h2 id="showcase-heading" className="flex items-center gap-2 text-base font-semibold">
              <Sparkles aria-hidden className="size-4 text-primary" />
              See a finished example first
            </h2>
            <p className="text-sm text-muted-foreground">
              A backhaul link of {run.topology_name} was degraded on purpose. This run was detected,
              investigated, and scored in advance, so you can see every step without waiting. It
              cannot be changed and is never deleted.
            </p>
            <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {incident && (
                <Link to={`/incidents/${incident.id}`} className={linkClass}>
                  Its incident, {incident.display_id}
                </Link>
              )}
              {benchmarkId && (
                <Link to={`/benchmarks/${benchmarkId}`} className={linkClass}>
                  An example benchmark
                </Link>
              )}
            </p>
          </div>
          <Button asChild>
            <Link to={`/simulations/${run.id}`}>
              Open the example
              <ArrowRight aria-hidden />
            </Link>
          </Button>
        </CardContent>
      </Card>
    </section>
  )
}

function Overview({ data }: { data: Dashboard }) {
  if (data.simulations === 0)
    return (
      <EmptyState
        icon={Activity}
        title="No simulations yet"
        action={
          <Button asChild>
            <Link to="/simulations/new">Start the first one</Link>
          </Button>
        }
      >
        Simulations are deleted after a day. Start one, detect its anomalies, and investigate what
        went wrong.
      </EmptyState>
    )
  return (
    <>
      {data.showcase && <ShowcaseCard showcase={data.showcase} />}
      <Metrics data={data} />
      <div className="grid gap-8 lg:grid-cols-2 lg:gap-6">
        <Panel
          id="severe"
          title="Severe incidents"
          link={{ to: '/incidents', label: 'All incidents' }}
        >
          {data.severe_incidents.length === 0 ? (
            <EmptyState icon={CircleCheck} title="No severe incident is active">
              High and critical incidents appear here until they are resolved.
            </EmptyState>
          ) : (
            <Card className="gap-0 py-0">
              <IncidentLinks incidents={data.severe_incidents} />
            </Card>
          )}
        </Panel>
        <Panel
          id="latest"
          title="Latest simulations"
          link={{ to: '/simulations', label: 'All simulations' }}
        >
          <LatestRuns runs={data.latest_runs} />
        </Panel>
      </div>
    </>
  )
}

function HowItWorks() {
  return (
    <section aria-labelledby="workflow-heading" className="space-y-3">
      <h2 id="workflow-heading" className="text-lg font-semibold">
        How it works
      </h2>
      <Card className="py-5">
        <CardContent className="px-5">
          <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {WORKFLOW.map(([step, text], index) => (
              <li key={step} className="flex gap-3">
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-semibold text-primary">
                  {index + 1}
                </span>
                <div className="space-y-0.5">
                  <p className="text-sm font-medium">{step}</p>
                  <p className="text-sm text-muted-foreground">{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
    </section>
  )
}

export default function DashboardPage() {
  const backendReady = useBackendReady()
  const dashboard = useQuery({ ...dashboardQuery, enabled: backendReady })

  return (
    <>
      <PageHeader
        title="RANOps AI"
        description="Break a simulated 5G / Open RAN network, find out what went wrong, and see how good the diagnosis is."
        actions={
          <Button asChild>
            <Link to="/simulations/new">
              <Plus aria-hidden />
              New simulation
            </Link>
          </Button>
        }
      />
      <div className="space-y-8">
        {dashboard.isError ? (
          <ErrorState error={dashboard.error} onRetry={() => void dashboard.refetch()} />
        ) : dashboard.isPending ? (
          <PageLoading label="Loading the latest numbers…" />
        ) : (
          <Overview data={dashboard.data} />
        )}
        <HowItWorks />
      </div>
    </>
  )
}
