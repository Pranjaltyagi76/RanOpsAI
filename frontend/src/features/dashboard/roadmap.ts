export type PhaseStatus = 'done' | 'in-progress' | 'planned'

export interface RoadmapPhase {
  phase: number
  name: string
  status: PhaseStatus
}

/** Mirrors the tracker in context/phasewise_roadmap.md — update both together. */
export const ROADMAP: RoadmapPhase[] = [
  { phase: 0, name: 'Foundation and skeleton deployment', status: 'in-progress' },
  { phase: 1, name: 'Data model and topology', status: 'in-progress' },
  { phase: 2, name: 'Telemetry simulator', status: 'in-progress' },
  { phase: 3, name: 'Fault injection (first 3 scenarios)', status: 'in-progress' },
  { phase: 4, name: 'Anomaly detection', status: 'in-progress' },
  { phase: 5, name: 'Incidents', status: 'in-progress' },
  { phase: 6, name: 'Investigation (deterministic)', status: 'in-progress' },
  { phase: 7, name: 'Evaluation and benchmarks', status: 'in-progress' },
  { phase: 8, name: 'All 10 scenarios, Mystery mode, optional AI', status: 'in-progress' },
  { phase: 9, name: 'Reports and polish', status: 'planned' },
  { phase: 10, name: 'Testing and hardening', status: 'planned' },
  { phase: 11, name: 'Public release', status: 'planned' },
]
