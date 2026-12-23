import { Card } from '@/components/ui/card'
import { formatNumber, formatShare, readable } from '@/lib/format'
import type { Summary } from '@/types/benchmark'

const HEAD_CLASS = 'px-4 py-3 text-right font-medium first:text-left'
const CELL_CLASS = 'px-4 py-2.5 text-right tabular-nums'

const number = (value: number | null) => (value === null ? '–' : formatNumber(value))
const minutes = (value: number | null) => (value === null ? '–' : `${formatNumber(value)} min`)

const GROUPS: { title: string; rows: [string, (summary: Summary) => string][] }[] = [
  {
    title: 'Diagnosis of the fault',
    rows: [
      ['Root cause right', (s) => formatShare(s.root_cause_top1)],
      ['Root cause among the first three', (s) => formatShare(s.root_cause_top3)],
      ['Root component right', (s) => formatShare(s.root_component_hit)],
      ['Not sure', (s) => formatShare(s.abstain_rate)],
      ['Affected components, overlap', (s) => formatShare(s.component_jaccard)],
      ['Evidence that belongs to the fault', (s) => formatShare(s.evidence_precision)],
      ['Symptoms found', (s) => formatShare(s.evidence_recall)],
      ['Relevant recommendations', (s) => formatShare(s.check_relevance)],
    ],
  },
  {
    title: 'All incidents',
    rows: [
      ['Diagnosed right', (s) => `${s.incidents_right} of ${s.incidents}`],
      [
        'False alarms not blamed on a fault',
        (s) => (s.false_alarms ? `${s.false_alarms_dismissed} of ${s.false_alarms}` : '–'),
      ],
      ['Rules kept', (s) => formatShare(s.policy_compliance)],
      ['Incidents per run with a fault', (s) => number(s.incidents_per_fault_run)],
      ['Incidents per run without one', (s) => number(s.incidents_per_normal_run)],
    ],
  },
  {
    title: 'Detection',
    rows: [
      ['Faults detected', (s) => formatShare(s.detection_recall)],
      // Without a fault every detection is false, so a precision of 0 % would say nothing.
      ['Precision', (s) => (s.fault_cases ? formatShare(s.detection_precision) : '–')],
      ['False detections', (s) => number(s.false_positives)],
      [
        'False alarms per 100 series-hours',
        (s) => number(s.false_positives_per_100_series_hours),
      ],
      ['Median delay', (s) => minutes(s.median_delay_points)],
      ['Delay, 90th percentile', (s) => minutes(s.p90_delay_points)],
    ],
  },
]

/** The whole suite in the first column, then every scenario on its own. */
export function SummaryTable({
  overall,
  scenarios,
}: {
  overall: Summary
  scenarios: Record<string, Summary>
}) {
  const columns = [overall, ...Object.values(scenarios)]
  return (
    <Card className="overflow-x-auto py-0">
      <table className="w-full text-sm whitespace-nowrap">
        <thead className="border-b text-xs text-muted-foreground">
          <tr>
            <th className={`${HEAD_CLASS} sticky left-0 bg-card`}>Metric</th>
            {['Whole suite', ...Object.keys(scenarios).map(readable)].map((name) => (
              <th key={name} scope="col" className={HEAD_CLASS}>
                {name}
              </th>
            ))}
          </tr>
        </thead>
        {GROUPS.map((group) => (
          <tbody key={group.title} className="border-b last:border-0">
            <tr>
              <th
                scope="rowgroup"
                colSpan={columns.length + 1}
                className="px-4 pt-4 pb-1 text-left text-xs font-semibold"
              >
                {group.title}
              </th>
            </tr>
            {group.rows.map(([label, value]) => (
              <tr key={label}>
                <th scope="row" className="sticky left-0 min-w-36 bg-card px-4 py-2.5 text-left font-normal whitespace-normal text-muted-foreground sm:whitespace-nowrap">
                  {label}
                </th>
                {columns.map((summary, index) => (
                  <td key={index} className={`${CELL_CLASS} ${index === 0 ? 'font-medium' : ''}`}>
                    {value(summary)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </Card>
  )
}
