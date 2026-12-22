import { X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import type { NetworkComponent } from '@/types/topology'
import { NO_FILTER, type TopologyFilter } from './filter'
import { COMPONENT_TYPES, STATUS_STYLE, STATUSES, TYPE_STYLE } from './presentation'

function toggle<T>(values: T[], value: T): T[] {
  return values.includes(value) ? values.filter((v) => v !== value) : [...values, value]
}

const CHIP_CLASS =
  'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition-colors outline-none enabled:cursor-pointer enabled:hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-40 aria-pressed:border-primary aria-pressed:bg-primary/15'

export function TopologyFilters({
  components,
  filter,
  onChange,
}: {
  components: NetworkComponent[]
  filter: TopologyFilter
  onChange: (filter: TopologyFilter) => void
}) {
  const active = filter.types.length + filter.statuses.length > 0

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <div role="group" aria-label="Filter by component type" className="flex flex-wrap gap-1.5">
        {COMPONENT_TYPES.map((type) => {
          const { icon: Icon, label, text } = TYPE_STYLE[type]
          const count = components.filter((c) => c.component_type === type).length
          return (
            <button
              key={type}
              type="button"
              className={CHIP_CLASS}
              aria-pressed={filter.types.includes(type)}
              onClick={() => onChange({ ...filter, types: toggle(filter.types, type) })}
            >
              <Icon className={cn('size-3.5', text)} aria-hidden />
              {label}
              <span className="text-muted-foreground tabular-nums">{count}</span>
            </button>
          )
        })}
      </div>

      <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-1.5">
        {STATUSES.map((status) => {
          const count = components.filter((c) => c.status === status).length
          const pressed = filter.statuses.includes(status)
          return (
            <button
              key={status}
              type="button"
              className={CHIP_CLASS}
              aria-pressed={pressed}
              disabled={count === 0 && !pressed}
              onClick={() => onChange({ ...filter, statuses: toggle(filter.statuses, status) })}
            >
              <span
                className={cn('size-2 rounded-full', STATUS_STYLE[status].dot)}
                aria-hidden
              />
              {STATUS_STYLE[status].label}
              <span className="text-muted-foreground tabular-nums">{count}</span>
            </button>
          )
        })}
      </div>

      {active && (
        <Button size="sm" variant="ghost" onClick={() => onChange(NO_FILTER)}>
          <X aria-hidden />
          Clear filters
        </Button>
      )}
    </div>
  )
}
