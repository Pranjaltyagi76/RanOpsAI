import { useQuery } from '@tanstack/react-query'
import { LoaderCircle, SearchCheck } from 'lucide-react'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import type { IncidentDetail } from '@/types/incident'
import { AskAi } from './AskAi'
import { DiagnosisView } from './DiagnosisView'
import { investigationQuery, useInvestigate } from './queries'

/** Starts the investigation of an incident, or shows its result. */
export function InvestigationSection({ incident }: { incident: IncidentDetail }) {
  return (
    <section aria-labelledby="investigation-heading" className="space-y-3">
      <h2 id="investigation-heading" className="text-lg font-semibold">
        Investigation
      </h2>
      {incident.investigation ? (
        <Result incidentId={incident.id} />
      ) : (
        <StartInvestigation incidentId={incident.id} />
      )}
    </section>
  )
}

function StartInvestigation({ incidentId }: { incidentId: string }) {
  const investigate = useInvestigate(incidentId)
  return (
    <Card className="py-5">
      <CardContent className="space-y-4 px-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <p className="max-w-2xl text-sm text-muted-foreground">
            Find the most likely cause. Fixed rules compare the telemetry and the network with
            troubleshooting runbooks. No AI is involved, so the same incident always gives the same
            answer.
          </p>
          <Button disabled={investigate.isPending} onClick={() => investigate.mutate('demo')}>
            {investigate.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden />
            ) : (
              <SearchCheck aria-hidden />
            )}
            {investigate.isPending ? 'Investigating…' : 'Investigate'}
          </Button>
        </div>
        {investigate.isError && <ErrorState error={investigate.error} />}
        <AskAi incidentId={incidentId} />
      </CardContent>
    </Card>
  )
}

function Result({ incidentId }: { incidentId: string }) {
  const investigation = useQuery(investigationQuery(incidentId))
  if (investigation.isError)
    return <ErrorState error={investigation.error} onRetry={() => void investigation.refetch()} />
  if (investigation.isPending) return <Loading label="Loading investigation…" />
  return <DiagnosisView investigation={investigation.data} />
}
