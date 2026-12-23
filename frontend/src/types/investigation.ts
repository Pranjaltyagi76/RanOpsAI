/** Mirrors backend `app/services/investigation/diagnosis.py` and `app/schemas/investigation.py`. */

export interface Evidence {
  component_key: string
  metric: string
  metric_label: string
  unit: string
  /** Simulated time of the observed value. */
  at: string
  /** null: nothing was reported. */
  observed_value: number | null
  /** Median before the incident. */
  baseline_value: number
  observation: string
}

export interface CheckResult {
  check_id: string
  expects: string
  satisfied: boolean
  detail: string
}

export interface Hypothesis {
  hypothesis: string
  title: string
  summary: string
  runbook_version: number
  root_component: string | null
  /** Share of its checks that are satisfied. */
  score: number
  checks: CheckResult[]
}

export interface Diagnosis {
  incident_id: string
  headline: string
  primary_hypothesis: string
  root_component: string | null
  affected_components: string[]
  topology_finding: string
  evidence: Evidence[]
  /** Best supported first, then explanations that could not be tested. */
  alternative_hypotheses: string[]
  recommended_checks: { check_id: string; text: string }[]
  /** All tested explanations, best first. */
  hypotheses: Hypothesis[]
  /** Evidence score from 0 to 1, not a probability. */
  confidence: number
  confidence_parts: {
    coverage: number
    margin: number
    completeness: number
    abstain_threshold: number
  }
  abstained: boolean
  abstain_reason: string | null
  provider: string
  is_fallback: boolean
  agent_version: string
}

export interface Investigation {
  id: string
  incident_id: string
  created_at: string
  diagnosis: Diagnosis
}
