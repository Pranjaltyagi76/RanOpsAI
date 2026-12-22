import type { ComponentStatus, ComponentType, NetworkComponent } from '@/types/topology'

/** An empty list means "any". */
export interface TopologyFilter {
  types: ComponentType[]
  statuses: ComponentStatus[]
}

export const NO_FILTER: TopologyFilter = { types: [], statuses: [] }

export function matchesFilter(filter: TopologyFilter, component: NetworkComponent): boolean {
  return (
    (filter.types.length === 0 || filter.types.includes(component.component_type)) &&
    (filter.statuses.length === 0 || filter.statuses.includes(component.status))
  )
}
