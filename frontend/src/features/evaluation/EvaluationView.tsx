import { CircleAlert } from 'lucide-react'

import { Fact } from '@/components/Fact'
import { OutcomeBadge } from '@/components/OutcomeBadge'
import { Card, CardContent } from '@/components/ui/card'
import { formatDateTime, formatShare, formatSimTime, readable } from '@/lib/format'
import type { Evaluation, IncidentRole, RunScore, Truth } from '@/types/evaluation'

const HEAD_CLASS = 'py-2 pr-4 text-left font-medium whitespace-nowrap last:pr-0'
const CELL_CLASS = 'py-2 pr-4 whitespace-nowrap last:pr-0'

const ROLE: Record<IncidentRole, string> = {
  main: 'The fault',
  related: 'The same fault again',
  false_alarm: 'False alarm',
}

const RULE: Record<string, string> = {
  schema_valid: 'complete and well-formed',
  evidence_is_stored_data: 'evidence matches the stored data',
  no_hidden_label_in_context: 'the answer was not visible to it',
  no_commands_recommended: 'recommends no commands',
  confidence_in_range: 'evidence score between 0 and 1',
}

function headline(truth: Truth, scores: RunScore): string {
  if (!scores.detection.is_fault)
    return truth.scenario_name
      ? `Nothing was wrong: it was the harmless scenario “${truth.scenario_name}”`
      : 'Nothing was wrong: the run was normal operation'
  return `It was ${readable(truth.root_cause).toLowerCase()} on ${truth.target_component_key}`
}

function verdict(scores: RunScore): string {
  const { detection, diagnosis, incidents, abstained } = scores
  if (!diagnosis) {
    if (incidents.length === 0) return 'No incident was raised, which is right.'
    const fooled = incidents.filter((incident) => incident.outcome === 'wrong').length
    return fooled === 0
      ? 'There were false alarms, but no diagnosis blamed a fault.'
      : 'A false alarm was mistaken for a fault.'
  }
  if (detection.true_positives === 0) return 'Nobody noticed the fault.'
  if (abstained) return 'The fault was noticed, but the diagnosis was not sure about the cause.'
  if (!incidents.some((incident) => incident.role === 'main'))
    return 'The fault was noticed only after it was over, so it was not diagnosed.'
  if (diagnosis.root_cause_top1 && diagnosis.root_component_hit)
    return 'The diagnosis found the right cause at the right place.'
  if (diagnosis.root_cause_top1) return 'The diagnosis found the right cause, but the wrong place.'
  return diagnosis.root_cause_top3
    ? 'The diagnosis was wrong, but had the right cause among its alternatives.'
    : 'The diagnosis was wrong.'
}

export function EvaluationView({ evaluation }: { evaluation: Evaluation }) {
  const { truth, scores } = evaluation
  const { detection, diagnosis, incidents } = scores
  const broken = [
    ...new Set(
      incidents.flatMap((incident) =>
        Object.entries(incident.policy)
          .filter(([, kept]) => !kept)
          .map(([rule]) => rule),
      ),
    ),
  ]

  return (
    <Card className="py-5">
      <CardContent className="space-y-6 px-5">
        <div className="space-y-2">
          <h3 className="text-base font-semibold">{headline(truth, scores)}</h3>
          <p className="text-sm">{verdict(scores)}</p>
          {truth.started_at && truth.ended_at && detection.is_fault && (
            <p className="text-sm text-muted-foreground">
              Scenario “{truth.scenario_name}”, {truth.severity} severity, from{' '}
              {formatSimTime(truth.started_at)} to {formatSimTime(truth.ended_at)} simulated time.
              It affected {truth.affected_component_keys.join(', ')}.
            </p>
          )}
        </div>

        <dl className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          {detection.is_fault && (
            <Fact label="Noticed after">
              {detection.delay_points === null ? 'Never' : `${detection.delay_points} min`}
            </Fact>
          )}
          <Fact label="False detections">{detection.false_positives}</Fact>
          {diagnosis && (
            <>
              <Fact label="Components, overlap">{formatShare(diagnosis.component_jaccard)}</Fact>
              <Fact label="Evidence that belongs">
                {formatShare(diagnosis.evidence_precision)}
              </Fact>
              <Fact label="Symptoms found">{formatShare(diagnosis.evidence_recall)}</Fact>
              <Fact label="Useful advice">{formatShare(diagnosis.check_relevance)}</Fact>
            </>
          )}
        </dl>

        {incidents.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b text-xs text-muted-foreground">
                <tr>
                  <th className={HEAD_CLASS}>Incident</th>
                  <th className={HEAD_CLASS}>What it was</th>
                  <th className={HEAD_CLASS}>Diagnosis</th>
                  <th className={HEAD_CLASS}>Result</th>
                </tr>
              </thead>
              <tbody>
                {incidents.map((incident) => (
                  <tr key={incident.incident_id} className="border-b last:border-0">
                    <td className={`${CELL_CLASS} tabular-nums`}>{incident.incident_id}</td>
                    <td className={CELL_CLASS}>{ROLE[incident.role]}</td>
                    <td className={CELL_CLASS}>
                      {incident.hypothesis ? readable(incident.hypothesis) : 'Not usable'}
                      {incident.root_component && ` on ${incident.root_component}`}
                    </td>
                    <td className={CELL_CLASS}>
                      <OutcomeBadge outcome={incident.outcome} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {broken.length > 0 && (
          <p className="flex items-center gap-2 text-sm">
            <CircleAlert className="size-4 shrink-0 text-destructive" aria-hidden />
            Rules a diagnosis broke: {broken.map((rule) => RULE[rule] ?? readable(rule)).join(', ')}.
          </p>
        )}
        <p className="text-xs text-muted-foreground">
          {evaluation.scoring_version}, {formatDateTime(evaluation.created_at)}. Synthetic data:
          this says nothing about real networks.
        </p>
      </CardContent>
    </Card>
  )
}
