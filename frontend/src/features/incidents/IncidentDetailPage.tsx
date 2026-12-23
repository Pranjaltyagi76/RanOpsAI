import { useQuery } from '@tanstack/react-query'
import { CircleCheck } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Fact } from '@/components/Fact'
import { Loading } from '@/components/Loading'
import { PageError } from '@/components/PageError'
import { PageHeader } from '@/components/PageHeader'
import { PageLoading } from '@/components/PageLoading'
import { ReportLink } from '@/components/ReportLink'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { DetectionTable } from '@/features/detection/DetectionTable'
import { detectionsQuery } from '@/features/detection/queries'
import { SeverityBadge } from '@/features/detection/SeverityBadge'
import { simulationQuery } from '@/features/simulations/queries'
import { TelemetryExplorer } from '@/features/telemetry/TelemetryExplorer'
import { InvestigationSection } from '@/features/investigation/InvestigationSection'
import { useBackendReady } from '@/hooks/useBackendWarmup'
import { formatDateTime, formatSimTime } from '@/lib/format'
import type { IncidentDetail, IncidentStatus } from '@/types/incident'
import type { SimulationRun } from '@/types/simulation'
import { AffectedNetwork } from './AffectedNetwork'
import { IncidentStatusBadge } from './IncidentStatusBadge'
import { IncidentTimeline } from './IncidentTimeline'
import { incidentQuery, useSetIncidentStatus } from './queries'

const ACTION_LABEL: Record<IncidentStatus, string> = {
  open: 'Set to open',
  investigating: 'Mark as investigating',
  resolved: 'Mark as resolved',
}

function StatusActions({ incident }: { incident: IncidentDetail }) {
  const setStatus = useSetIncidentStatus(incident.id)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {incident.allowed_statuses.map((status) => (
          <Button
            key={status}
            size="sm"
            variant={status === 'resolved' ? 'default' : 'outline'}
            disabled={setStatus.isPending}
            onClick={() => setStatus.mutate(status)}
          >
            {incident.status === 'resolved' && status === 'open' ? 'Reopen' : ACTION_LABEL[status]}
          </Button>
        ))}
      </div>
      {setStatus.isSuccess && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <CircleCheck className="size-4 shrink-0 text-success" aria-hidden />
          Saved. The incident is now {setStatus.data.status}.
        </p>
      )}
      {setStatus.isError && <ErrorState error={setStatus.error} />}
    </div>
  )
}

function IncidentFacts({ incident }: { incident: IncidentDetail }) {
  return (
    <Card className="py-5">
      <CardContent className="space-y-5 px-5">
        <dl className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          <Fact label="Severity">
            <SeverityBadge severity={incident.severity} />
          </Fact>
          <Fact label="Status">
            <IncidentStatusBadge status={incident.status} />
          </Fact>
          <Fact label="Simulated time">
            <span className="tabular-nums">
              {formatSimTime(incident.started_at)}–{formatSimTime(incident.ended_at)}
            </span>
          </Fact>
          <Fact label="Detections">{incident.detection_count}</Fact>
          <Fact label="Topology">{incident.topology_name}</Fact>
          <Fact label="Simulation">
            <Link
              to={`/simulations/${incident.run_id}`}
              className="underline underline-offset-4"
            >
              {formatDateTime(incident.run_created_at)}
            </Link>
          </Fact>
        </dl>
        <StatusActions incident={incident} />
      </CardContent>
    </Card>
  )
}

function IncidentEvidence({ incident, run }: { incident: IncidentDetail; run: SimulationRun }) {
  const [params, setParams] = useSearchParams()
  const detections = useQuery(detectionsQuery(run, { incident_id: incident.id }))
  const [lead] = incident.component_keys

  return (
    <>
      <section aria-labelledby="timeline-heading" className="space-y-3">
        <h2 id="timeline-heading" className="text-lg font-semibold">
          Timeline
        </h2>
        {detections.isError ? (
          <ErrorState error={detections.error} onRetry={() => void detections.refetch()} />
        ) : detections.isPending ? (
          <Loading label="Loading detections…" />
        ) : (
          <>
            {detections.data.items.length < detections.data.total && (
              <p className="text-sm text-muted-foreground">
                Showing the first {detections.data.items.length} of {detections.data.total}{' '}
                detections.
              </p>
            )}
            <IncidentTimeline run={run} detections={detections.data.items} />
          </>
        )}
      </section>

      <AffectedNetwork
        incident={incident}
        run={run}
        selectedKey={params.get('component') ?? lead}
        onSelect={(component) =>
          setParams({ component }, { replace: true, preventScrollReset: true })
        }
      />

      {detections.isSuccess && (
        <section aria-labelledby="detections-heading" className="space-y-3">
          <h2 id="detections-heading" className="text-lg font-semibold">
            Detections
          </h2>
          <DetectionTable detections={detections.data.items} />
        </section>
      )}

      <section aria-labelledby="telemetry-heading" className="space-y-3">
        <h2 id="telemetry-heading" className="text-lg font-semibold">
          Telemetry
        </h2>
        <TelemetryExplorer run={run} defaultComponentKey={lead} />
      </section>
    </>
  )
}

export default function IncidentDetailPage() {
  const { incidentId = '' } = useParams()
  const backendReady = useBackendReady()
  const incident = useQuery({ ...incidentQuery(incidentId), enabled: backendReady })
  const runId = incident.data?.run_id
  const run = useQuery({ ...simulationQuery(runId ?? ''), enabled: runId !== undefined })

  if (incident.isError)
    return (
      <PageError
        error={incident.error}
        onRetry={() => void incident.refetch()}
        back={{ to: '/incidents', label: 'All incidents' }}
      />
    )
  if (incident.isPending)
    return <PageLoading label="Loading incident…" />

  return (
    <>
      <PageHeader
        title={incident.data.title}
        description={incident.data.summary}
        actions={
          <span className="flex items-center gap-3">
            <span className="text-sm text-muted-foreground tabular-nums">
              {incident.data.display_id}
            </span>
            <ReportLink kind="incidents" id={incident.data.id} />
          </span>
        }
      />
      <div className="space-y-8">
        <IncidentFacts incident={incident.data} />
        <InvestigationSection incident={incident.data} />
        {run.isError ? (
          <ErrorState error={run.error} onRetry={() => void run.refetch()} />
        ) : run.isPending ? (
          <Loading label="Loading simulation…" />
        ) : (
          <IncidentEvidence incident={incident.data} run={run.data} />
        )}
      </div>
    </>
  )
}
