import type { ComponentType } from './topology'

/** Mirrors backend `app/schemas/detection.py`. */

export type IncidentSeverity = 'low' | 'medium' | 'high' | 'critical'
export type DetectorName = 'stat' | 'iforest' | 'gap' | 'drift'

export interface DetectionFeature {
  metric: string
  label: string
  unit: string
  observed: number
  baseline: number
  /** In standard deviations of fault-free data. */
  deviation: number
}

export interface Detection {
  id: string
  incident_id: string | null
  incident_display_id: string | null
  component_id: string
  component_key: string
  component_type: ComponentType
  /** "multivariate" when a detector judges all metrics together. */
  metric: string
  metric_label: string
  unit: string | null
  detector: DetectorName
  detector_version: string
  started_at: string
  ended_at: string
  duration_points: number
  score: number
  threshold: number
  severity: IncidentSeverity
  observed: number | null
  baseline: number | null
  explanation: string
  features: DetectionFeature[]
}
