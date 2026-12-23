import { useQuery } from '@tanstack/react-query'
import { ChartLine, Table } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'

import { ErrorState } from '@/components/ErrorState'
import { Field, Select } from '@/components/Field'
import { Loading } from '@/components/Loading'
import { Button } from '@/components/ui/button'
import { detectionsQuery } from '@/features/detection/queries'
import { COMPONENT_TYPES, TYPE_STYLE } from '@/features/topology/presentation'
import { topologyGraphQuery } from '@/features/topology/queries'
import { formatSimTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { SimulationRun } from '@/types/simulation'
import type { NetworkComponent } from '@/types/topology'
import { ChartLegend } from './ChartLegend'
import { MetricChart } from './MetricChart'
import { overlaysFor } from './overlays'
import { telemetryQuery } from './queries'
import { TelemetryTable } from './TelemetryTable'

/** Simulated time always starts here (backend `RUN_EPOCH`). */
const RUN_EPOCH = Date.UTC(2026, 0, 1)
const HOUR = 3_600_000

function RunTelemetry({
  run,
  components,
  defaultComponentKey,
}: {
  run: SimulationRun
  components: NetworkComponent[]
  defaultComponentKey?: string
}) {
  const [params, setParams] = useSearchParams()
  const hours = (run.points * run.interval_seconds) / 3600
  const [from, setFrom] = useState(0)
  const [to, setTo] = useState(hours)
  const [asTable, setAsTable] = useState(false)

  const wantedKey = params.get('component') ?? defaultComponentKey
  const component =
    components.find((c) => c.component_key === wantedKey) ??
    components.find((c) => c.component_type === 'cell') ??
    components[0]
  const metric = params.get('metric') ?? ''

  const detected = run.detection_status === 'completed'
  const detections = useQuery({
    ...detectionsQuery(run, { component_id: component.id }),
    enabled: detected,
  })
  const found = (detected && detections.data?.items) || []

  const telemetry = useQuery(
    telemetryQuery(run.id, {
      componentId: component.id,
      metric,
      from: new Date(RUN_EPOCH + from * HOUR).toISOString(),
      to: new Date(RUN_EPOCH + to * HOUR).toISOString(),
      bounds: detected,
    }),
  )
  // The unfiltered response lists the component's metrics, for the metric dropdown.
  const allMetrics = useQuery(
    telemetryQuery(run.id, {
      componentId: component.id,
      metric: '',
      from: new Date(RUN_EPOCH).toISOString(),
      to: new Date(RUN_EPOCH + hours * HOUR).toISOString(),
      bounds: detected,
    }),
  )

  const setParam = (changes: Record<string, string>) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous)
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        return next
      },
      { replace: true },
    )

  const hourOptions = Array.from({ length: hours + 1 }, (_, hour) => hour)

  return (
    <div id="telemetry" className="scroll-mt-20 space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Component" className="w-48">
          <Select
            value={component.component_key}
            // Metrics differ per component type, so a new component resets the metric.
            onChange={(event) => setParam({ component: event.target.value, metric: '' })}
          >
            {COMPONENT_TYPES.map((type) => (
              <optgroup key={type} label={TYPE_STYLE[type].label}>
                {components
                  .filter((c) => c.component_type === type)
                  .map((c) => (
                    <option key={c.id}>{c.component_key}</option>
                  ))}
              </optgroup>
            ))}
          </Select>
        </Field>
        <Field label="Metric" className="w-52">
          <Select value={metric} onChange={(event) => setParam({ metric: event.target.value })}>
            <option value="">All metrics</option>
            {allMetrics.data?.series.map((series) => (
              <option key={series.metric} value={series.metric}>
                {series.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="From" className="w-24">
          <Select value={from} onChange={(event) => setFrom(Number(event.target.value))}>
            {hourOptions
              .filter((hour) => hour < to)
              .map((hour) => (
                <option key={hour} value={hour}>
                  {formatSimTime(RUN_EPOCH + hour * HOUR)}
                </option>
              ))}
          </Select>
        </Field>
        <Field label="To" className="w-24">
          <Select value={to} onChange={(event) => setTo(Number(event.target.value))}>
            {hourOptions
              .filter((hour) => hour > from)
              .map((hour) => (
                <option key={hour} value={hour}>
                  {formatSimTime(RUN_EPOCH + hour * HOUR)}
                </option>
              ))}
          </Select>
        </Field>
        <Button
          variant="outline"
          className="ml-auto"
          onClick={() => setAsTable((current) => !current)}
        >
          {asTable ? <ChartLine aria-hidden /> : <Table aria-hidden />}
          {asTable ? 'Show charts' : 'Show table'}
        </Button>
      </div>

      {detected && !asTable && <ChartLegend />}
      {detections.isError && (
        <ErrorState error={detections.error} onRetry={() => void detections.refetch()} />
      )}

      {telemetry.isError ? (
        <ErrorState error={telemetry.error} onRetry={() => void telemetry.refetch()} />
      ) : telemetry.isPending ? (
        <Loading label="Loading telemetry…" />
      ) : (
        <div
          aria-busy={telemetry.isPlaceholderData}
          className={cn('space-y-3', telemetry.isPlaceholderData && 'opacity-60')}
        >
          {asTable ? (
            <TelemetryTable series={telemetry.data.series} />
          ) : (
            <div
              className={cn('grid gap-4', telemetry.data.series.length > 1 && 'lg:grid-cols-2')}
            >
              {telemetry.data.series.map((series) => (
                <MetricChart
                  key={series.metric}
                  series={series}
                  overlays={overlaysFor(series.metric, found)}
                />
              ))}
            </div>
          )}
          <p className="text-xs text-muted-foreground">
            Synthetic data in simulated time (UTC).
            {telemetry.data.series.some((series) => series.downsampled) &&
              ' Neighbouring points are averaged; pick a shorter range for every point.'}
          </p>
        </div>
      )}
    </div>
  )
}

/** Charts for one completed run. The chosen component and metric are kept in the URL. */
export function TelemetryExplorer({
  run,
  defaultComponentKey,
}: {
  run: SimulationRun
  /** Shown until the user picks a component. */
  defaultComponentKey?: string
}) {
  const graph = useQuery(topologyGraphQuery(run.topology_id))

  if (graph.isPending) return <Loading label="Loading components…" />
  if (graph.isError)
    return <ErrorState error={graph.error} onRetry={() => void graph.refetch()} />
  return (
    <RunTelemetry
      key={run.id}
      run={run}
      components={graph.data.nodes}
      defaultComponentKey={defaultComponentKey}
    />
  )
}
