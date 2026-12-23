import { useQueries, useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'

import { Field, Select } from '@/components/Field'
import { Button } from '@/components/ui/button'
import { COMPONENT_TYPES, TYPE_STYLE } from '@/features/topology/presentation'
import { topologiesQuery, topologyGraphQuery } from '@/features/topology/queries'
import { formatSimTime } from '@/lib/format'
import { INCIDENT_STATUS, SEVERITY } from './presentation'
import type { IncidentFilter } from './queries'

/** Simulated time always starts here (backend `RUN_EPOCH`). */
const RUN_EPOCH = Date.UTC(2026, 0, 1)
const HOUR = 3_600_000
/** The longest run has 720 points of one minute. */
const HOURS = Array.from({ length: 13 }, (_, hour) =>
  new Date(RUN_EPOCH + hour * HOUR).toISOString(),
)

const options = (labels: Record<string, { label: string }>) =>
  Object.entries(labels).map(([value, { label }]) => (
    <option key={value} value={value}>
      {label}
    </option>
  ))

/** Components of all topologies; the same key means the same place in each of them. */
function useComponentKeys() {
  const topologies = useQuery(topologiesQuery)
  const nodes = useQueries({
    queries: (topologies.data?.items ?? []).map((topology) => topologyGraphQuery(topology.id)),
  }).flatMap((graph) => graph.data?.nodes ?? [])
  return new Map(nodes.map((node) => [node.component_key, node.component_type]))
}

export function IncidentFilters({
  filter,
  onChange,
  onClear,
}: {
  filter: IncidentFilter
  onChange: (changes: IncidentFilter) => void
  onClear: () => void
}) {
  const components = useComponentKeys()
  const { severity = '', status = '', component_key = '', from = '', to = '' } = filter

  return (
    <div className="flex flex-wrap items-end gap-3">
      <Field label="Severity" className="w-32">
        <Select value={severity} onChange={(e) => onChange({ severity: e.target.value })}>
          <option value="">Any</option>
          {options(SEVERITY)}
        </Select>
      </Field>
      <Field label="Status" className="w-36">
        <Select value={status} onChange={(e) => onChange({ status: e.target.value })}>
          <option value="">Any</option>
          {options(INCIDENT_STATUS)}
        </Select>
      </Field>
      <Field label="Component" className="w-44">
        <Select
          value={component_key}
          onChange={(e) => onChange({ component_key: e.target.value })}
        >
          <option value="">Any</option>
          {/* Keeps the choice visible while the component list loads. */}
          {component_key && !components.has(component_key) && <option>{component_key}</option>}
          {COMPONENT_TYPES.map((type) => (
            <optgroup key={type} label={TYPE_STYLE[type].label}>
              {[...components]
                .filter(([, componentType]) => componentType === type)
                .map(([key]) => key)
                .toSorted()
                .map((key) => (
                  <option key={key}>{key}</option>
                ))}
            </optgroup>
          ))}
        </Select>
      </Field>
      <Field label="Active from" className="w-28">
        <Select value={from} onChange={(e) => onChange({ from: e.target.value })}>
          <option value="">Any</option>
          {HOURS.filter((hour) => !to || hour < to).map((hour) => (
            <option key={hour} value={hour}>
              {formatSimTime(hour)}
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Active until" className="w-28">
        <Select value={to} onChange={(e) => onChange({ to: e.target.value })}>
          <option value="">Any</option>
          {HOURS.filter((hour) => !from || hour > from).map((hour) => (
            <option key={hour} value={hour}>
              {formatSimTime(hour)}
            </option>
          ))}
        </Select>
      </Field>
      {Object.values(filter).some(Boolean) && (
        <Button variant="ghost" onClick={onClear}>
          <X aria-hidden />
          {filter.run_id ? 'Show all simulations' : 'Clear filters'}
        </Button>
      )}
    </div>
  )
}
