import { useQuery } from '@tanstack/react-query'
import { Eye, LoaderCircle } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Loading } from '@/components/Loading'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { incidentsQuery } from '@/features/incidents/queries'
import type { SimulationRun } from '@/types/simulation'
import { EvaluationView } from './EvaluationView'
import { evaluationQuery, useEvaluate } from './queries'

/** Reveals what was injected into a run, once every incident has been investigated. */
export function EvaluationSection({ run }: { run: SimulationRun }) {
  const evaluation = useQuery(evaluationQuery(run))
  return (
    <section aria-labelledby="evaluation-heading" className="space-y-3">
      <h2 id="evaluation-heading" className="text-lg font-semibold">
        Score
      </h2>
      {evaluation.isError ? (
        <ErrorState error={evaluation.error} onRetry={() => void evaluation.refetch()} />
      ) : evaluation.isPending ? (
        <Loading label="Loading score…" />
      ) : evaluation.data ? (
        <EvaluationView evaluation={evaluation.data} />
      ) : (
        <StartEvaluation run={run} />
      )}
    </section>
  )
}

function StartEvaluation({ run }: { run: SimulationRun }) {
  const incidents = useQuery(incidentsQuery({ run_id: run.id }))
  const evaluate = useEvaluate(run)

  if (incidents.isError)
    return <ErrorState error={incidents.error} onRetry={() => void incidents.refetch()} />
  if (incidents.isPending) return <Loading label="Loading incidents…" />

  const waiting = incidents.data.items.filter((incident) => !incident.investigation)
  return (
    <Card className="py-5">
      <CardContent className="space-y-4 px-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          {waiting.length > 0 ? (
            <p className="max-w-2xl text-sm text-muted-foreground">
              Investigate every incident first, then you can see what was really injected and how
              good the diagnoses are. Still to do:{' '}
              {waiting.map((incident, index) => (
                <span key={incident.id}>
                  {index > 0 && ', '}
                  <Link
                    to={`/incidents/${incident.id}`}
                    className="font-medium text-foreground underline underline-offset-4"
                  >
                    {incident.display_id}
                  </Link>
                </span>
              ))}
              .
            </p>
          ) : (
            <>
              <p className="max-w-2xl text-sm text-muted-foreground">
                {incidents.data.total === 0
                  ? 'No incident was found. See whether something was missed.'
                  : 'Every incident is investigated. See what was really injected and how good the diagnoses are.'}{' '}
                This run is public, so the answer is then visible to everybody.
              </p>
              <Button disabled={evaluate.isPending} onClick={() => evaluate.mutate()}>
                {evaluate.isPending ? (
                  <LoaderCircle className="animate-spin" aria-hidden />
                ) : (
                  <Eye aria-hidden />
                )}
                {evaluate.isPending ? 'Scoring…' : 'Reveal the answer'}
              </Button>
            </>
          )}
        </div>
        {evaluate.isError && <ErrorState error={evaluate.error} />}
      </CardContent>
    </Card>
  )
}
