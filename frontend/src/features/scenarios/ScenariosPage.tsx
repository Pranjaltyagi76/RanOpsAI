import { useQuery } from '@tanstack/react-query'
import { Play } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import type { Scenario } from '@/types/scenario'
import { scenariosQuery } from './queries'
import { describeTargets } from './targets'

function ScenarioCard({ scenario }: { scenario: Scenario }) {
  return (
    <Card className="gap-4">
      <CardHeader>
        <CardTitle className="text-base">{scenario.name}</CardTitle>
        <CardDescription>{scenario.description}</CardDescription>
      </CardHeader>
      <CardContent className="text-sm">
        <span className="text-muted-foreground">Target: </span>
        {describeTargets(scenario)}
      </CardContent>
      <CardFooter className="mt-auto">
        {scenario.available ? (
          <Button asChild size="sm" variant="outline">
            <Link
              to={`/simulations/new?scenario=${scenario.id}`}
              aria-label={`Simulate ${scenario.name}`}
            >
              <Play aria-hidden />
              Simulate
            </Link>
          </Button>
        ) : (
          <Badge variant="secondary">Coming in Phase 8</Badge>
        )}
      </CardFooter>
    </Card>
  )
}

export default function ScenariosPage() {
  const backendReady = useBackendReady()
  const scenarios = useQuery({ ...scenariosQuery, enabled: backendReady })

  return (
    <>
      <PageHeader
        title="Scenario library"
        description="Faults and controls you can inject into a simulation. Every scenario comes in low, medium, and high severity."
      />
      {scenarios.isError ? (
        <ErrorState error={scenarios.error} onRetry={() => void scenarios.refetch()} />
      ) : scenarios.isPending ? (
        <Loading label={backendReady ? 'Loading scenarios…' : 'Waiting for the backend…'} />
      ) : scenarios.data.items.length === 0 ? (
        <p className="py-12 text-sm text-muted-foreground">
          No scenarios yet. Seed the database with <code>python -m scripts.seed</code>.
        </p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {scenarios.data.items.map((scenario) => (
            <ScenarioCard key={scenario.id} scenario={scenario} />
          ))}
        </div>
      )}
    </>
  )
}
