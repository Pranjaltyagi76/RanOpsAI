import type { RunScore } from './evaluation'
import type { FaultSeverity } from './scenario'
import type { JobStatus } from './simulation'

/** Mirrors backend `app/schemas/benchmark.py`. */

export interface Suite {
  name: string
  cases: number
  scenario_ids: string[]
  topology_keys: string[]
  seeds: number[]
}

export interface BenchmarkStart {
  suite: string
  threshold: number
  persistence: number
}

/** null: there was nothing to judge, for example no fault runs. */
export interface Summary {
  cases: number
  fault_cases: number
  missed_faults: number
  true_positives: number
  false_positives: number
  detection_precision: number | null
  detection_recall: number | null
  detection_f1: number | null
  false_positives_per_100_series_hours: number | null
  median_delay_points: number | null
  p90_delay_points: number | null
  detections_per_run: number
  root_cause_top1: number | null
  root_cause_top3: number | null
  root_component_hit: number | null
  component_jaccard: number | null
  evidence_precision: number | null
  evidence_recall: number | null
  check_relevance: number | null
  abstain_rate: number | null
  incidents: number
  incidents_right: number
  false_alarms: number
  false_alarms_dismissed: number
  incidents_per_fault_run: number | null
  incidents_per_normal_run: number | null
  policy_compliance: number | null
}

export interface Benchmark {
  id: string
  name: string
  suite: string
  status: JobStatus
  error: string | null
  is_baseline: boolean
  is_showcase: boolean
  completed_cases: number
  total_cases: number
  created_at: string
  completed_at: string | null
  /** null until the benchmark has completed. */
  summary: Summary | null
}

export interface BenchmarkCase {
  scenario_id: string
  topology_key: string
  target_component_key: string
  severity: FaultSeverity
  seed: number
  scores: RunScore
}

export interface BenchmarkDetail extends Benchmark {
  configuration: {
    simulator_version: string
    detectors: Record<string, { version: string }>
    agent_version: string
    scoring_version: string
    commit: string | null
    [setting: string]: unknown
  }
  scenarios: Record<string, Summary>
  cases: BenchmarkCase[]
}

export type MetricKind = 'share' | 'rate' | 'points'

export interface MetricChange {
  metric: string
  label: string
  kind: MetricKind
  higher_is_better: boolean
  before: number | null
  after: number | null
  /** Whether a change for the worse can count as a regression. */
  has_rule: boolean
  regression: boolean
}

export interface Comparison {
  benchmark: Benchmark
  against: Benchmark
  /** False: other cases or scoring rules, so regressions are not judged. */
  comparable: boolean
  changes: MetricChange[]
}
