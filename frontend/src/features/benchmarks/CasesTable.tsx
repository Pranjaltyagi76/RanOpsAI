import { OutcomeBadge } from '@/components/OutcomeBadge'
import { Card } from '@/components/ui/card'
import { readable } from '@/lib/format'
import type { BenchmarkCase } from '@/types/benchmark'
import type { RunScore } from '@/types/evaluation'

const HEAD_CLASS = 'px-4 py-3 text-left font-medium'
const CELL_CLASS = 'px-4 py-2.5'

function noticed({ detection }: RunScore): string {
  if (!detection.is_fault)
    return detection.false_positives === 0 ? 'Nothing, right' : 'False alarm'
  return detection.delay_points === null ? 'Missed' : `After ${detection.delay_points} min`
}

function Outcomes({ scores }: { scores: RunScore }) {
  if (scores.incidents.length === 0)
    return scores.detection.is_fault ? <OutcomeBadge outcome="wrong" /> : <>–</>
  return (
    <span className="flex flex-wrap gap-1.5">
      {scores.incidents.map((incident) => (
        <span
          key={incident.incident_id}
          title={`${incident.incident_id}: ${incident.hypothesis ? readable(incident.hypothesis) : 'not usable'}${incident.root_component ? ` on ${incident.root_component}` : ''}`}
        >
          <OutcomeBadge outcome={incident.outcome} />
        </span>
      ))}
    </span>
  )
}

export function CasesTable({ cases }: { cases: BenchmarkCase[] }) {
  return (
    <Card className="max-h-[32rem] overflow-auto py-0">
      <table className="w-full text-sm whitespace-nowrap">
        <thead className="sticky top-0 bg-card text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
          <tr>
            <th className={HEAD_CLASS}>Scenario</th>
            <th className={HEAD_CLASS}>Target</th>
            <th className={HEAD_CLASS}>Severity</th>
            <th className={HEAD_CLASS}>Network</th>
            <th className={HEAD_CLASS}>Seed</th>
            <th className={HEAD_CLASS}>Noticed</th>
            <th className={HEAD_CLASS}>Diagnosis per incident</th>
          </tr>
        </thead>
        <tbody>
          {cases.map((item) => (
            <tr
              key={`${item.scenario_id} ${item.topology_key} ${item.seed}`}
              className="border-b last:border-0"
            >
              <td className={CELL_CLASS}>{readable(item.scenario_id)}</td>
              <td className={CELL_CLASS}>{item.target_component_key}</td>
              <td className={CELL_CLASS}>{readable(item.severity)}</td>
              <td className={CELL_CLASS}>{item.topology_key}</td>
              <td className={`${CELL_CLASS} tabular-nums`}>{item.seed}</td>
              <td className={CELL_CLASS}>{noticed(item.scores)}</td>
              <td className={CELL_CLASS}>
                <Outcomes scores={item.scores} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}
