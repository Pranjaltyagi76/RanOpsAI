import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { Card, CardContent } from '@/components/ui/card'
import { formatNumber, formatSimTime } from '@/lib/format'
import type { TelemetrySeries } from '@/types/simulation'
import { NO_OVERLAYS, type Overlays, OVERLAY_STYLE } from './overlays'

const AXIS_TICK = { fill: 'var(--muted-foreground)', fontSize: 11 }

const MINUTE = 60_000

/** Ticks on round clock times, about six per chart. */
function timeTicks(start: number, end: number): number[] {
  const minutes = (end - start) / MINUTE
  const step = ([10, 30, 60, 120].find((size) => minutes / size <= 6.5) ?? 240) * MINUTE
  const first = Math.ceil(start / step) * step
  return Array.from({ length: Math.floor((end - first) / step) + 1 }, (_, i) => first + i * step)
}

function summarize(series: TelemetrySeries) {
  const values = series.points.flatMap(([, value]) => (value === null ? [] : [value]))
  if (values.length === 0) return null
  return {
    min: Math.min(...values),
    mean: values.reduce((sum, value) => sum + value, 0) / values.length,
    max: Math.max(...values),
  }
}

/**
 * Hides an alert limit that is far from the data. Right after a level change the limit jumps to
 * many times the metric's own range, and drawing that would flatten the metric itself.
 */
function nearData(limit: number | null, summary: ReturnType<typeof summarize>) {
  if (limit === null || summary === null) return null
  const margin = Math.max((summary.max - summary.min) / 2, Math.abs(summary.mean) * 0.001)
  return limit >= summary.min - margin && limit <= summary.max + margin ? limit : null
}

/** One metric per chart: units differ, so series never share an axis. */
export function MetricChart({
  series,
  overlays = NO_OVERLAYS,
}: {
  series: TelemetrySeries
  overlays?: Overlays
}) {
  const summary = summarize(series)
  const data = series.points.map(([time, value], index) => {
    const [low, high] = series.bounds?.[index] ?? [null, null]
    return {
      time: Date.parse(time),
      value,
      low,
      high,
      lowLine: nearData(low, summary),
      highLine: nearData(high, summary),
    }
  })
  const unit = series.unit === 'count' ? '' : ` ${series.unit}`

  return (
    <Card className="gap-3 py-4">
      <CardContent className="space-y-3 px-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h3 className="text-sm font-medium">
            {series.label}
            <span className="ml-1.5 text-xs font-normal text-muted-foreground">
              {series.unit}
            </span>
          </h3>
          {summary && (
            <p className="text-xs text-muted-foreground tabular-nums">
              min {formatNumber(summary.min)} · mean {formatNumber(summary.mean)} · max{' '}
              {formatNumber(summary.max)}
            </p>
          )}
        </div>
        {data.length === 0 ? (
          <p className="flex h-48 items-center justify-center text-sm text-muted-foreground">
            No data in this time range.
          </p>
        ) : (
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={data}
                syncId="telemetry"
                margin={{ top: 4, right: 4, bottom: 0, left: 0 }}
              >
                <CartesianGrid stroke="var(--border)" vertical={false} />
                <XAxis
                  dataKey="time"
                  type="number"
                  domain={['dataMin', 'dataMax']}
                  ticks={timeTicks(data[0].time, data[data.length - 1].time)}
                  tickFormatter={formatSimTime}
                  tick={AXIS_TICK}
                  tickLine={false}
                  axisLine={{ stroke: 'var(--border)' }}
                  minTickGap={16}
                />
                <YAxis
                  domain={['auto', 'auto']}
                  tickFormatter={formatNumber}
                  tick={AXIS_TICK}
                  tickLine={false}
                  axisLine={false}
                  width={52}
                />
                <Tooltip
                  isAnimationActive={false}
                  cursor={{ stroke: 'var(--muted-foreground)', strokeWidth: 1 }}
                  content={({ active, payload, label }) => {
                    const point = payload?.[0]?.payload as (typeof data)[number] | undefined
                    const value = point?.value
                    if (!active || label === undefined) return null
                    return (
                      <div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
                        <p className="text-sm font-semibold tabular-nums">
                          {typeof value === 'number' ? `${formatNumber(value)}${unit}` : 'No data'}
                        </p>
                        <p className="text-muted-foreground">{formatSimTime(Number(label))}</p>
                        {typeof point?.high === 'number' && (
                          <p className="text-muted-foreground">
                            Alert above {formatNumber(point.high)}
                            {unit}
                          </p>
                        )}
                        {typeof point?.low === 'number' && (
                          <p className="text-muted-foreground">
                            Alert below {formatNumber(point.low)}
                            {unit}
                          </p>
                        )}
                      </div>
                    )
                  }}
                />
                {(['anomalies', 'gaps'] as const).flatMap((kind) =>
                  overlays[kind].map(([start, end]) => (
                    <ReferenceArea
                      key={`${kind}-${start}`}
                      x1={start}
                      x2={end}
                      fill={OVERLAY_STYLE[kind].fill}
                      fillOpacity={OVERLAY_STYLE[kind].opacity}
                      ifOverflow="hidden"
                    />
                  )),
                )}
                {series.bounds &&
                  (['lowLine', 'highLine'] as const).map((side) => (
                    <Line
                      key={side}
                      dataKey={side}
                      type="linear"
                      stroke="var(--muted-foreground)"
                      strokeWidth={1}
                      strokeDasharray="4 3"
                      dot={false}
                      activeDot={false}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                  ))}
                {/* Missing telemetry stays a visible gap: never connect across nulls. */}
                <Line
                  dataKey="value"
                  type="linear"
                  stroke="var(--chart-line)"
                  strokeWidth={1.5}
                  strokeLinejoin="round"
                  dot={false}
                  activeDot={{ r: 4, stroke: 'var(--card)', strokeWidth: 2 }}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
