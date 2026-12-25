import type { Incident } from './incident'
import type { SimulationRun } from './simulation'

/** Mirrors backend `app/schemas/dashboard.py`. */

/** Averages over the whole newest completed run. */
export interface NetworkHealth {
  run: SimulationRun
  availability_pct: number | null
  /** As the user groups see it. */
  latency_ms: number | null
  packet_loss_pct: number | null
}

/** A finished example: simulated, detected, investigated, and scored in advance. */
export interface Showcase {
  run: SimulationRun
  incident: Incident | null
  benchmark_id: string | null
}

export interface Dashboard {
  simulations: number
  unresolved_incidents: number
  anomalies: number
  /** null: no run has completed yet */
  network: NetworkHealth | null
  latest_runs: SimulationRun[]
  /** Unresolved ones of high or critical severity. */
  severe_incidents: Incident[]
  /** null until the showcase has been seeded */
  showcase: Showcase | null
}
