import type { IncidentSeverity } from './detection'
import type { ComponentType, LinkType } from './topology'

/** Mirrors backend `app/schemas/incident.py`. */

export type IncidentStatus = 'open' | 'investigating' | 'resolved'

export interface Incident {
  id: string
  /** Counts from INC-0001 within its run. */
  display_id: string
  run_id: string
  run_created_at: string
  topology_id: string
  topology_name: string
  title: string
  summary: string
  severity: IncidentSeverity
  status: IncidentStatus
  /** Simulated time of the first and last anomalous point. */
  started_at: string
  ended_at: string
  /** Nearest to the core first. */
  component_keys: string[]
  detection_count: number
}

export interface AffectedComponent {
  id: string
  component_key: string
  name: string
  component_type: ComponentType
  link_type: LinkType | null
  severity: IncidentSeverity
  detection_count: number
  started_at: string
  ended_at: string
}

export interface IncidentDetail extends Incident {
  /** What the status can be changed to now. */
  allowed_statuses: IncidentStatus[]
  components: AffectedComponent[]
}
