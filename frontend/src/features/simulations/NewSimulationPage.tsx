import { useQuery } from '@tanstack/react-query'
import { Database, Play } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'

import { EmptyState } from '@/components/EmptyState'
import { ErrorState } from '@/components/ErrorState'
import { Field, Input, Select } from '@/components/Field'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { scenariosQuery } from '@/features/scenarios/queries'
import { canTarget } from '@/features/scenarios/targets'
import { topologiesQuery, topologyGraphQuery } from '@/features/topology/queries'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDuration } from '@/lib/format'
import type { FaultSeverity, Scenario } from '@/types/scenario'
import type { TopologySummary } from '@/types/topology'
import { MysteryCard } from './MysteryCard'
import { useStartSimulation } from './queries'

const LENGTHS = [
  { points: 240, label: '4 hours' },
  { points: 360, label: '6 hours (default)' },
  { points: 720, label: '12 hours' },
]

/** Fault-free points before a scenario starts (backend `WARMUP_POINTS`). */
const WARMUP_POINTS = 180
const DURATIONS = [30, 60, 90, 120, 180]

const SEVERITY_LABEL: Record<FaultSeverity, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
}

const MIN_SEED = 10_000
const MAX_SEED = 2 ** 31 - 1

function SimulationForm({
  topologies,
  scenarios,
}: {
  topologies: TopologySummary[]
  scenarios: Scenario[]
}) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const start = useStartSimulation()
  const [topologyId, setTopologyId] = useState(topologies.at(-1)?.id ?? '')
  const [scenarioId, setScenarioId] = useState(params.get('scenario') ?? '')
  const [chosenTarget, setChosenTarget] = useState('')
  const [chosenSeverity, setChosenSeverity] = useState<FaultSeverity>('medium')
  const [chosenDuration, setChosenDuration] = useState(60)
  const [points, setPoints] = useState(360)
  const [seed, setSeed] = useState('')

  const graph = useQuery(topologyGraphQuery(topologyId))
  const scenario = scenarios.find((item) => item.id === scenarioId)

  // Earlier choices may not fit a newly chosen scenario, topology, or length.
  const targets = scenario
    ? (graph.data?.nodes.filter((component) => canTarget(scenario, component)) ?? [])
    : []
  const target = targets.find((component) => component.id === chosenTarget) ?? targets[0]
  const severity = scenario?.severity_options.includes(chosenSeverity)
    ? chosenSeverity
    : (scenario?.severity_options[0] ?? chosenSeverity)
  const durations = DURATIONS.filter((duration) => WARMUP_POINTS + duration <= points)
  const duration = Math.min(chosenDuration, durations.at(-1) ?? chosenDuration)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    start.mutate(
      {
        topology_id: topologyId,
        points,
        ...(seed && { seed: Number(seed) }),
        ...(scenario &&
          target && {
            scenario: {
              id: scenario.id,
              target_component_id: target.id,
              severity,
              duration_points: duration,
            },
          }),
      },
      {
        // The run itself never says what was injected, so open it at the component just chosen.
        onSuccess: (run) =>
          void navigate(
            `/simulations/${run.id}${scenario && target ? `?component=${target.component_key}` : ''}`,
          ),
      },
    )
  }

  return (
    <Card className="max-w-xl">
      <CardContent>
        <form onSubmit={submit} className="space-y-5">
          <Field label="Topology">
            <Select value={topologyId} onChange={(event) => setTopologyId(event.target.value)}>
              {topologies.map((topology) => (
                <option key={topology.id} value={topology.id}>
                  {topology.name} ({topology.component_count} components)
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="Scenario"
            hint={scenario?.description ?? 'Fault-free telemetry for the whole network.'}
          >
            <Select
              value={scenario?.id ?? ''}
              onChange={(event) => setScenarioId(event.target.value)}
            >
              <option value="">None (normal operation)</option>
              {scenarios.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </Select>
          </Field>
          {graph.isError && (
            <ErrorState error={graph.error} onRetry={() => void graph.refetch()} />
          )}
          {scenario && (
            <fieldset className="space-y-5 border-l-2 pl-4">
              <legend className="sr-only">Scenario options</legend>
              <Field label="Target">
                <Select
                  value={target?.id ?? ''}
                  disabled={!target}
                  onChange={(event) => setChosenTarget(event.target.value)}
                >
                  {targets.map((component) => (
                    <option key={component.id} value={component.id}>
                      {component.component_key}
                    </option>
                  ))}
                </Select>
              </Field>
              <div className="grid gap-5 sm:grid-cols-2">
                <Field label="Severity">
                  <Select
                    value={severity}
                    onChange={(event) => setChosenSeverity(event.target.value as FaultSeverity)}
                  >
                    {scenario.severity_options.map((option) => (
                      <option key={option} value={option}>
                        {SEVERITY_LABEL[option]}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Duration">
                  <Select
                    value={duration}
                    onChange={(event) => setChosenDuration(Number(event.target.value))}
                  >
                    {durations.map((option) => (
                      <option key={option} value={option}>
                        {formatDuration(option, 60)}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
              <p className="text-xs text-muted-foreground">
                It starts at 03:00 simulated time. The run does not say which scenario was injected
                until all of its incidents are investigated and scored.
              </p>
            </fieldset>
          )}
          <Field label="Simulated length" hint="One data point per simulated minute.">
            <Select value={points} onChange={(event) => setPoints(Number(event.target.value))}>
              {LENGTHS.map((length) => (
                <option key={length.points} value={length.points}>
                  {length.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="Seed (optional)"
            hint="The same choices and seed always produce the same data. Use 10000 or higher, or leave it empty for a random one."
          >
            <Input
              type="number"
              inputMode="numeric"
              min={MIN_SEED}
              max={MAX_SEED}
              step={1}
              placeholder="Random"
              value={seed}
              onChange={(event) => setSeed(event.target.value)}
            />
          </Field>
          {start.isError && <ErrorState error={start.error} />}
          <Button type="submit" disabled={start.isPending || (scenario && !target)}>
            <Play aria-hidden />
            {start.isPending ? 'Starting…' : 'Start simulation'}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

export default function NewSimulationPage() {
  const backendReady = useBackendReady()
  const topologies = useQuery({ ...topologiesQuery, enabled: backendReady })
  const scenarios = useQuery({ ...scenariosQuery, enabled: backendReady })
  const failed = [topologies, scenarios].find((query) => query.isError)

  return (
    <>
      <PageHeader
        title="New simulation"
        description="Generates telemetry for every component of a network, with a fault scenario if you choose one."
      />
      {failed?.error ? (
        <ErrorState error={failed.error} onRetry={() => void failed.refetch()} />
      ) : !topologies.data || !scenarios.data ? (
        <PageLoading label="Loading options…" />
      ) : topologies.data.items.length === 0 ? (
        <EmptyState icon={Database} title="No topologies yet">
          The database is still empty. Fill it with <code>python -m scripts.seed</code>.
        </EmptyState>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,36rem)_minmax(0,24rem)]">
          <SimulationForm topologies={topologies.data.items} scenarios={scenarios.data.items} />
          <MysteryCard />
        </div>
      )}
    </>
  )
}
