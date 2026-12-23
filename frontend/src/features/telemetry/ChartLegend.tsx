import { OVERLAY_STYLE } from './overlays'

const AREAS = [
  { ...OVERLAY_STYLE.anomalies, label: 'Anomaly' },
  { ...OVERLAY_STYLE.gaps, label: 'Missing data' },
]

/** Explains the detection overlays; the metric itself is named by each chart's title. */
export function ChartLegend() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground">
      {AREAS.map(({ label, fill, opacity }) => (
        <li key={label} className="flex items-center gap-2">
          <svg width="16" height="12" aria-hidden>
            <rect width="16" height="12" rx="2" fill={fill} fillOpacity={opacity * 2} />
          </svg>
          {label}
        </li>
      ))}
      <li className="flex items-center gap-2">
        <svg width="20" height="12" aria-hidden>
          <line x1="0" x2="20" y1="6" y2="6" stroke="currentColor" strokeDasharray="4 3" />
        </svg>
        Alert limit of the statistical detector, where it is near the data
      </li>
    </ul>
  )
}
