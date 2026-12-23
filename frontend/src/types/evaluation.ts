import type { FaultSeverity } from './scenario'

/** Mirrors backend `app/schemas/evaluation.py`. */

export interface Truth {
  root_cause: string
  affected_component_keys: string[]
  /** null when the run was started without a scenario, like all below. */
  scenario_id: string | null
  scenario_name: string | null
  target_component_key: string | null
  severity: FaultSeverity | null
  started_at: string | null
  ended_at: string | null
}

export type IncidentRole = 'main' | 'related' | 'false_alarm'
export type Outcome = 'right' | 'wrong' | 'unsure'

export interface IncidentScore {
  /** As shown to people: INC-0001. */
  incident_id: string
  role: IncidentRole
  outcome: Outcome
  hypothesis: string | null
  root_component: string | null
  /** Rule name to whether it was kept. */
  policy: Record<string, boolean>
}

export interface RunScore {
  detection: {
    is_fault: boolean
    true_positives: number
    false_positives: number
    /** null: no fault, or nobody noticed it. */
    delay_points: number | null
    series_hours: number
  }
  /** About the main incident; null when there was no fault to find. */
  diagnosis: {
    /** null, like the next two: the diagnosis abstained. */
    root_cause_top1: boolean | null
    root_cause_top3: boolean | null
    root_component_hit: boolean | null
    component_jaccard: number
    evidence_precision: number | null
    evidence_recall: number
    check_relevance: number | null
  } | null
  abstained: boolean
  incidents: IncidentScore[]
}

export interface Evaluation {
  run_id: string
  created_at: string
  scoring_version: string
  truth: Truth
  scores: RunScore
}
