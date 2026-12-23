import { useQuery } from '@tanstack/react-query'
import { Database, Play } from 'lucide-react'
import { Link } from 'react-router'

import { EmptyState } from '@/components/EmptyState'
import { ErrorState } from '@/components/ErrorState'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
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
        <Button asChild size="sm" variant="outline">
          <Link
            to={`/simulations/new?scenario=${scenario.id}`}
            aria-label={`Simulate ${scenario.name}`}
          >
            <Play aria-hidden />
            Simulate
          </Link>
        </Button>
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
        description="Faults and controls you can inject into a simulation. All but a complete outage come in low, medium, and high severity."
      />
      {scenarios.isError ? (
        <ErrorState error={scenarios.error} onRetry={() => void scenarios.refetch()} />
      ) : scenarios.isPending ? (
        <PageLoading label="Loading scenarios…" />
      ) : scenarios.data.items.length === 0 ? (
        <EmptyState icon={Database} title="No scenarios yet">
          The database is still empty. Fill it with <code>python -m scripts.seed</code>.
        </EmptyState>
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
