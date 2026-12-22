import { Card } from '@/components/ui/card'
import { formatNumber, formatSimTime } from '@/lib/format'
import type { TelemetrySeries } from '@/types/simulation'

/** Same data as the charts, for reading exact values or using a screen reader. */
export function TelemetryTable({ series }: { series: TelemetrySeries[] }) {
  const times = series[0]?.points.map(([time]) => time) ?? []

  return (
    <Card className="max-h-[32rem] overflow-auto py-0">
      <table className="w-full text-right text-sm whitespace-nowrap tabular-nums">
        <thead className="sticky top-0 bg-card text-xs text-muted-foreground shadow-[0_1px_0_var(--border)]">
          <tr>
            <th className="px-4 py-3 text-left font-medium">Time</th>
            {series.map(({ metric, label, unit }) => (
              <th key={metric} className="px-4 py-3 font-medium">
                {label} ({unit})
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {times.map((time, index) => (
            <tr key={time} className="border-b last:border-0">
              <th className="px-4 py-1.5 text-left font-normal text-muted-foreground">
                {formatSimTime(time)}
              </th>
              {series.map(({ metric, points }) => {
                const value = points[index]?.[1] ?? null
                return (
                  <td key={metric} className="px-4 py-1.5">
                    {value === null ? 'No data' : formatNumber(value)}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}
