/** Mirrors backend `app/schemas/topology.py` and `app/schemas/common.py`. */

export type ComponentType = 'core' | 'transport_link' | 'cu' | 'du' | 'ru' | 'cell' | 'ue_group'
export type LinkType = 'backhaul' | 'midhaul' | 'fronthaul'
export type ComponentStatus = 'normal' | 'degraded' | 'critical'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface TopologySummary {
  id: string
  key: string
  name: string
  description: string
  version: number
  created_at: string
  component_count: number
}

export interface NetworkComponent {
  id: string
  component_key: string
  name: string
  component_type: ComponentType
  link_type: LinkType | null
  status: ComponentStatus
  metadata: Record<string, string | number | boolean | null>
}

/** Points downstream: from the component nearer the core to the one nearer the UEs. */
export interface TopologyEdge {
  id: string
  source: string
  target: string
}

export interface TopologyGraph {
  topology: TopologySummary
  nodes: NetworkComponent[]
  edges: TopologyEdge[]
}

export interface RelatedComponent {
  id: string
  component_key: string
  name: string
  component_type: ComponentType
  link_type: LinkType | null
  hops: number
}

export interface ComponentDetail extends NetworkComponent {
  topology_id: string
  topology_key: string
  upstream: RelatedComponent[]
  downstream: RelatedComponent[]
}
