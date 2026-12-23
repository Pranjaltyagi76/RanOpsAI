import { Link } from 'react-router'

import { Card } from '@/components/ui/card'
import { formatSimTime } from '@/lib/format'
import type { Detection, DetectorName } from '@/types/detection'
import { SeverityBadge } from './SeverityBadge'

const DETECTOR_LABEL: Record<DetectorName, string> = {
  stat: 'Statistical',
  iforest: 'Isolation Forest',
  gap: 'Data gap',
  drift: 'Slow drift',
}

const HEAD_CLASS = 'px-4 py-3 text-left font-medium whitespace-nowrap'
const CELL_CLASS = 'px-4 py-2.5 align-top'

export function DetectionTable({
  detections,
  showIncident = false,
}: {
  detections: Detection[]
  /** Link each detection to its incident. */
  showIncident?: boolean
}) {
  return (
    <Card className="max-h-96 overflow-auto py-0">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-card text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
          <tr>
            <th className={HEAD_CLASS}>Time</th>
            <th className={HEAD_CLASS}>Severity</th>
            <th className={HEAD_CLASS}>Component</th>
            <th className={HEAD_CLASS}>Metric</th>
            <th className={HEAD_CLASS}>Detector</th>
            {showIncident && <th className={HEAD_CLASS}>Incident</th>}
            <th className={HEAD_CLASS}>What happened</th>
          </tr>
        </thead>
        <tbody>
          {detections.map((detection) => (
            <tr key={detection.id} className="border-b last:border-0 hover:bg-accent/40">
              <td className={`${CELL_CLASS} whitespace-nowrap tabular-nums`}>
                {formatSimTime(detection.started_at)}–{formatSimTime(detection.ended_at)}
              </td>
              <td className={CELL_CLASS}>
                <SeverityBadge severity={detection.severity} />
              </td>
              <td className={`${CELL_CLASS} whitespace-nowrap`}>
                <Link
                  to={{ search: `?component=${detection.component_key}` }}
                  replace
                  preventScrollReset
                  className="font-medium underline-offset-4 hover:underline"
                  aria-label={`Show charts of ${detection.component_key}`}
                  onClick={() =>
                    document.getElementById('telemetry')?.scrollIntoView({ behavior: 'smooth' })
                  }
                >
                  {detection.component_key}
                </Link>
              </td>
              <td className={`${CELL_CLASS} whitespace-nowrap`}>{detection.metric_label}</td>
              <td className={`${CELL_CLASS} whitespace-nowrap`}>
                {DETECTOR_LABEL[detection.detector]}
              </td>
              {showIncident && (
                <td className={`${CELL_CLASS} whitespace-nowrap`}>
                  {detection.incident_id && (
                    <Link
                      to={`/incidents/${detection.incident_id}`}
                      className="font-medium underline-offset-4 hover:underline"
                    >
                      {detection.incident_display_id}
                    </Link>
                  )}
                </td>
              )}
              <td className={`${CELL_CLASS} min-w-60 text-muted-foreground`}>
                {detection.explanation}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}
