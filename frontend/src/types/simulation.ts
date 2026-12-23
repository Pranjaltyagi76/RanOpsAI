import type { FaultSeverity } from './scenario'
import type { ComponentType } from './topology'

/** Mirrors backend `app/schemas/simulation.py`. */

export type JobStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface SimulationRun {
  id: string
  label: string
  status: JobStatus
  stage: string | null
  error: string | null
  /** null: detection was never started. */
  detection_status: JobStatus | null
  topology_id: string
  topology_key: string
  topology_name: string
  is_mystery: boolean
  is_showcase: boolean
  points: number
  interval_seconds: number
  random_seed: number
  simulator_version: string
  created_at: string
  started_at: string | null
  completed_at: string | null
  expires_at: string | null
  detected_at: string | null
}

/** The server picks everything and keeps it to itself. */
export interface MysteryCreate {
  mystery: true
}

export interface SimulationCreate {
  topology_id: string
  points: number
  /** Omitted: the server picks a random seed. */
  seed?: number
  /** Omitted: normal operation. */
  scenario?: {
    id: string
    target_component_id: string
    severity: FaultSeverity
    duration_points: number
  }
}

export interface TelemetrySeries {
  metric: string
  label: string
  unit: string
  downsampled: boolean
  /** [ISO timestamp, value]; null marks missing telemetry. */
  points: [string, number | null][]
  range: [number | null, number | null][] | null
  /** Lowest and highest normal value per point; null for a side that is not watched. */
  bounds: [number | null, number | null][] | null
}

export interface Telemetry {
  run_id: string
  component_id: string
  component_key: string
  component_type: ComponentType
  interval_seconds: number
  series: TelemetrySeries[]
}
