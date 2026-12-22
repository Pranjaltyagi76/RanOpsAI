import type { ComponentType, LinkType } from './topology'

/** Mirrors backend `app/schemas/scenario.py`. */

export type FaultSeverity = 'low' | 'medium' | 'high'

export interface Scenario {
  id: string
  name: string
  description: string
  severity_options: FaultSeverity[]
  target_component_types: ComponentType[]
  /** Empty: any link type will do. */
  target_link_types: LinkType[]
  /** False: defined, but it cannot be simulated yet. */
  available: boolean
}
