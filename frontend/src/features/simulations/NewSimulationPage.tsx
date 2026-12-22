import { useQuery } from '@tanstack/react-query'
import { Play } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useNavigate } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Field, Input, Select } from '@/components/Field'
import { Loading } from '@/components/Loading'
import { PageHeader } from '@/components/PageHeader'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { topologiesQuery } from '@/features/topology/queries'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import type { TopologySummary } from '@/types/topology'
import { useStartSimulation } from './queries'

const LENGTHS = [
  { points: 240, label: '4 hours' },
  { points: 360, label: '6 hours (default)' },
  { points: 720, label: '12 hours' },
]

const MIN_SEED = 10_000
const MAX_SEED = 2 ** 31 - 1

function SimulationForm({ topologies }: { topologies: TopologySummary[] }) {
  const navigate = useNavigate()
  const start = useStartSimulation()
  const [topologyId, setTopologyId] = useState(topologies.at(-1)?.id ?? '')
  const [points, setPoints] = useState(360)
  const [seed, setSeed] = useState('')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    start.mutate(
      { topology_id: topologyId, points, ...(seed && { seed: Number(seed) }) },
      { onSuccess: (run) => void navigate(`/simulations/${run.id}`) },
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
          <Field label="Simulated length" hint="One data point per simulated minute.">
            <Select
              value={points}
              onChange={(event) => setPoints(Number(event.target.value))}
            >
              {LENGTHS.map((length) => (
                <option key={length.points} value={length.points}>
                  {length.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="Seed (optional)"
            hint="The same topology and seed always produce the same data. Use 10000 or higher, or leave it empty for a random one."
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
          <Button type="submit" disabled={start.isPending}>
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

  return (
    <>
      <PageHeader
        title="New simulation"
        description="Generates fault-free telemetry for every component of a network. Fault scenarios arrive in Phase 3."
      />
      {topologies.isError ? (
        <ErrorState error={topologies.error} onRetry={() => void topologies.refetch()} />
      ) : topologies.isPending ? (
        <Loading label={backendReady ? 'Loading topologies…' : 'Waiting for the backend…'} />
      ) : topologies.data.items.length === 0 ? (
        <p className="py-12 text-sm text-muted-foreground">
          No topologies yet. Seed the database with <code>python -m scripts.seed</code>.
        </p>
      ) : (
        <SimulationForm topologies={topologies.data.items} />
      )}
    </>
  )
}
