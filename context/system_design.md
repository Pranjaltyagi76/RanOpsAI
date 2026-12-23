# System Design — RANOps AI

| | |
|---|---|
| Purpose | Concrete design decisions, defaults, algorithms, and formulas to implement against. Use this when writing code; use `architecture.md` for module boundaries and flows. |
| Source of truth | [`../RANOps_AI_PROJECT.md`](../RANOps_AI_PROJECT.md) — this file refines it and must not contradict it. |
| Update rule | When an implementation changes a default, formula, or schema, update this file **in the same commit** and bump the relevant version (§11). Values marked *initial default* are expected to be tuned in their phase. |

---

## 1. Domain model

### 1.1 Component types and keys

| Type | `component_type` | Key pattern | Example |
|---|---|---|---|
| Core endpoint | `core` | `CORE-NN` | `CORE-01` |
| Backhaul link (CU↔Core, NG) | `transport_link`, `link_type=backhaul` | `LINK-BH-NN` | `LINK-BH-01` |
| Central Unit | `cu` | `CU-NN` | `CU-01` |
| Midhaul link (DU↔CU, F1) | `transport_link`, `link_type=midhaul` | `LINK-MH-NN` | `LINK-MH-02` |
| Distributed Unit | `du` | `DU-NN` | `DU-02` |
| Fronthaul link (RU↔DU, 7.2x) | `transport_link`, `link_type=fronthaul` | `LINK-FH-NN` | `LINK-FH-03` |
| Radio Unit | `ru` | `RU-NN` | `RU-04` |
| Cell | `cell` | `CELL-NN` | `CELL-01` |
| UE group | `ue_group` | `UEG-NN` | `UEG-02` |

Component keys are stable across runs and seeds; they are what ground truth and diagnoses refer to.

### 1.2 Graph

- Directed edges point **downstream** (towards UEs): `CORE → LINK-BH → CU → LINK-MH → DU → LINK-FH → RU → CELL → UEG`.
- "Upstream of X" = ancestors of X; "impact set of X" = X plus its descendants.
- NetworkX `DiGraph` built once per topology and cached in memory by (id, version), so bump the blueprint `version` whenever a seeded topology changes.
- Component `status` (`normal`, `degraded`, `critical`) is derived at read time, never stored. All runs share a topology, so status exists only for one run (`run_id=` on the topology endpoints): a component in an unresolved incident of that run is `degraded`, or `critical` if one of its own detections there is critical. Without a run every component is `normal`.

### 1.3 Seeded topologies

| Topology | Components | Series per run | Values per default run (360 pts) |
|---|---|---|---|
| `demo-small` | 13: 1 core, 1 BH, 1 CU, 1 MH, 1 DU, 2 FH, 2 RU, 2 cells, 2 UE groups | 55 | 19,800 |
| `demo-medium` | 23: 1 core, 1 BH, 1 CU, 2 MH, 2 DU, 4 FH, 4 RU, 4 cells, 4 UE groups | 99 | 35,640 |

In `demo-medium`, DU-01 → RU-01/02 → CELL-01/02 → UEG-01/02 and DU-02 → RU-03/04 → CELL-03/04 → UEG-03/04.

---

## 2. Metrics

### 2.1 Catalogue

The project spec's suggested list plus five extensions needed by the component table (`processing_delay_ms`, `tx_power_dbm`, `temperature_c`, `bandwidth_utilization_pct`, `active_sessions`).

| Metric | Unit | Valid range | Bad direction |
|---|---|---|---|
| `availability` | % | 0–100 | down |
| `cpu_utilization` | % | 0–100 | up |
| `memory_utilization` | % | 0–100 | up |
| `latency_ms` | ms | ≥ 0 | up |
| `processing_delay_ms` | ms | ≥ 0 | up |
| `packet_loss_pct` | % | 0–100 | up |
| `bandwidth_utilization_pct` | % | 0–100 | up |
| `throughput_mbps` | Mbps | ≥ 0 | down |
| `traffic_load_mbps` | Mbps | ≥ 0 | both |
| `active_ues` | count | ≥ 0 | both |
| `active_sessions` | count | ≥ 0 | both |
| `prb_utilization_pct` | % | 0–100 | up |
| `handover_failure_rate_pct` | % | 0–100 | up |
| `rsrp_dbm` | dBm | −140 to −44 | down |
| `sinr_db` | dB | −20 to 40 | down |
| `tx_power_dbm` | dBm | 0–50 | down |
| `temperature_c` | °C | −40 to 100 | up |

"Bad direction" drives detector polarity (§5.1): a metric only alerts in its bad direction; `both` alerts either way.

### 2.2 Metrics per component type and baselines (*initial defaults*)

Baseline = mean level before diurnal/noise. Noise σ is relative to baseline unless marked absolute.

| Type | Metric | Baseline | Noise σ |
|---|---|---|---|
| core | availability | 99.95 | 0.02 abs |
| core | latency_ms | 4 | 8 % |
| core | packet_loss_pct | 0.02 | 0.01 abs |
| transport_link | availability | 99.9 | 0.03 abs |
| transport_link | latency_ms | BH 6 · MH 2 · FH 0.2 | 8 % |
| transport_link | packet_loss_pct | 0.05 | 0.02 abs |
| transport_link | bandwidth_utilization_pct | 40 | 6 % |
| cu | availability | 99.95 | 0.02 abs |
| cu | cpu_utilization | 35 | 6 % |
| cu | memory_utilization | 50 | 3 % |
| cu | active_sessions | 400 per cell below it | 5 % |
| du | availability | 99.95 | 0.02 abs |
| du | cpu_utilization | 40 | 6 % |
| du | memory_utilization | 55 | 3 % |
| du | processing_delay_ms | 0.8 | 8 % |
| ru | availability | 99.9 | 0.03 abs |
| ru | tx_power_dbm | 40 | 0.3 abs |
| ru | temperature_c | 45 | 1.0 abs |
| cell | availability | 99.9 | 0.03 abs |
| cell | prb_utilization_pct | 45 | 8 % |
| cell | rsrp_dbm | −88 | 1.5 abs |
| cell | sinr_db | 15 | 1.2 abs |
| cell | handover_failure_rate_pct | 1.0 | 0.25 abs |
| cell | throughput_mbps | 250 | 8 % |
| cell | traffic_load_mbps | 180 | 8 % |
| ue_group | active_ues | 120 | 5 % |
| ue_group | throughput_mbps | 25 (average per UE) | 8 % |
| ue_group | latency_ms | 18 | 8 % |
| ue_group | packet_loss_pct | 0.1 | 0.03 abs |

All generated values are clamped to the valid range (§2.1).

---

## 3. Telemetry generation

### 3.1 Deterministic randomness

- Use `numpy.random.Generator(PCG64)` built from `numpy.random.SeedSequence`.
- Entropy per series: `[run_seed, crc32(topology_key), crc32(component_key), crc32(metric_name), SIM_VERSION_MAJOR]`.
- **Never use Python's built-in `hash()`** for seeding — it is randomized per process.
- Independent streams per series make results independent of iteration order and of which other series exist.
- Fault randomness (e.g., which metric drifts) uses its own `SeedSequence` derived from the run seed with a fixed `"fault"` salt. The choice of a Mystery incident is not derived from the seed (§4.4).

### 3.2 Normal signal model

For point index `t` (minutes since run start), for each series:

```text
diurnal(t)  = 1 + A · sin(2π · (t + φ) / P)          P = 1440, A per metric (0.05–0.25), φ = one busy hour per run and topology ± 60 min per series
drift(t)    = random walk, step σ_d = min(0.002 · |baseline|, 0.1 · σ), mean-reverting (θ = 0.02)
noise(t)    = Normal(0, σ)                            σ from §2.2
spike(t)    = harmless spike: p = 0.004 per point, magnitude 2–3 σ, length 1–2 points, in the bad direction

value(t)    = clamp( baseline · diurnal(t) + drift(t) + noise(t) + spike(t) )
```

- Traffic-like metrics (`traffic_load_mbps`, `prb_utilization_pct`, `active_ues`, `active_sessions`, `bandwidth_utilization_pct`, `cpu_utilization`) use larger `A` (0.15–0.25); availability and signal metrics use `A ≈ 0`.
- Harmless spikes are deliberately below the default detection persistence (§5.1) most of the time — they exist to create realistic false-positive pressure.

### 3.3 Cross-component coupling

Normal telemetry stays loosely consistent with the topology:
- Cell `traffic_load_mbps` drives cell `prb_utilization_pct` (≈ linear) and DU `cpu_utilization` (sum of its cells).
- UE-group `latency_ms` = its cell's radio latency component + sum of upstream link `latency_ms` + DU `processing_delay_ms`.
- Independent series are generated first; the coupled ones are then derived from them in a second pass, because DU CPU reads downstream cells while UE latency reads upstream links.
- A load-driven metric inherits the noise of the traffic behind it, so it adds only half of its own (§2.2) noise.
- Each ingredient (phase, drift, noise, spikes) has its own child stream, so a 720-point run starts with exactly the 360-point run of the same seed.
- Count metrics are rounded to whole numbers.

### 3.4 Simulation defaults

| Setting | Default | Notes |
|---|---|---|
| Interval | 60 s | Fixed for MVP |
| Points | 360 | Cap `MAX_RUN_POINTS` = 720 |
| Warm-up | 180 points | No fault before this |
| Fault window | 60 points | Configurable 10–180, must end before run end |
| Start time | `2026-01-01T00:00:00Z` | Fixed epoch → deterministic timestamps |

### 3.5 Storage

```text
telemetry_series(run_id, component_id, metric_name, start_at, interval_seconds, values REAL[])
```

- `float32` precision is sufficient; `NaN`/missing stored as SQL `NULL` array elements.
- Bulk insert all series of a run in one transaction.
- Reads return whole arrays; slicing/downsampling happens in Python with NumPy.

---

## 4. Fault injection

### 4.1 Mechanics

- A fault is applied to the generated normal arrays **after** generation, over `[fault_start, fault_end)`.
- Onset shape: linear ramp over the first 3 points (except `kpi_drift`, which ramps over the whole window, and `cell_outage` and `ru_failure`, which are steps).
- Offset is applied to the **target** component and propagated to the impact set with attenuation `α` per hop (*initial default* `α = 0.7`) along the metrics listed in "Propagates to". Amounts given for the impact set in §4.2 are applied as listed.
- A hop is one step between components that show the effect, not one graph edge: a slow link reaches its UE groups in one hop, because the nodes in between only pass the traffic on. Counting all 7 edges would leave 8 % of the fault and make it depend on how the graph is drawn.
- `add` and `scale` keep the series' own noise. `level` (PRB → 92 %) moves the window's mean to the level and keeps the noise around it.
- Only the fault window of the affected series changes. Everything else stays bit-identical to the fault-free run of the same seed.
- The window starts right after the warm-up (point 180), lasts 10–180 points, and ends within the run.
- Severity levels: `low`, `medium`, `high`.

### 4.2 Scenario catalogue (*initial defaults*)

| Scenario ID | Root cause label | Target | Injection (low / medium / high) | Propagates to |
|---|---|---|---|---|
| `backhaul_degradation` | `transport_link_degradation` | `LINK-BH-*` (MH variant allowed) | latency +30 / +80 / +200 ms; loss +0.5 / +2 / +5 pp | all UE groups downstream: latency, packet loss ↑ (link offset × α); throughput −5 / −15 / −30 % |
| `cell_congestion` | `cell_congestion` | `CELL-*` | traffic ×1.3 / ×1.6 / ×2.0; PRB → 85 / 92 / 98 % | that cell's UE group throughput −10 / −25 / −45 %, latency +5 / +15 / +40 ms |
| `ru_failure` | `radio_unit_failure` | `RU-*` | availability → 90 / 50 % ; high = all its telemetry stops (NULLs) | its cell: availability → 90 / 50 / 0 %, throughput, traffic, PRB ×0.9 / ×0.5 / ×0; its UE group throughput the same factor |
| `handover_failure_spike` | `handover_failure` | `CELL-*` | HO failure +3 / +8 / +15 pp | UE group packet loss +0.1 / +0.2 / +0.4 pp |
| `radio_interference` | `radio_interference` | `CELL-*` | SINR −4 / −8 / −14 dB | cell + UE group throughput −10 / −25 / −45 % |
| `traffic_surge` | `traffic_surge` | `UEG-*` (and its cell) | active UEs ×1.3 / ×1.7 / ×2.2; traffic same factor | cell PRB same factor, DU CPU ×1.15 / ×1.35 / ×1.6 (no hardware fault) |
| `du_saturation` | `du_saturation` | `DU-*` | CPU → 85 / 93 / 99 %; processing delay ×2 / ×4 / ×8 | cells and UE groups under the DU: throughput −5 / −15 / −35 %; UE latency +5 / +12 / +30 ms |
| `cell_outage` | `cell_outage` | `CELL-*` | step: availability, traffic, throughput, PRB → 0; only one severity (`high`) | its UE group active UEs and throughput → 0; other cells of the same DU: traffic +20 % |
| `kpi_drift` | `kpi_drift` | any component + one applicable metric | linear ramp to Δ = 4 / 8 / 12 σ by window end, in the bad direction | none |
| `normal_variation` | `no_fault` | any | harmless spike 2–4 points at +2 / +3 / +4 σ, or load swell ×1.2 | none |

`kpi_drift` was planned with 1.5 / 3 / 5 σ. That is no larger than harmless load swells, which reach about 4 σ, and was hardly ever found ([`benchmark.md` §8](benchmark.md)). Now `low` is as large as such a swell and is expected to be missed.

`normal_variation` draws its variation from the run seed. The spike hits one random metric in its bad direction. The swell is possible only for targets with a load metric (backhaul/midhaul/fronthaul link, CU, cell, UE group), and rises and falls back smoothly over the window.

### 4.3 Hidden vs public data

| Data | Lives in | Visible to |
|---|---|---|
| Scenario name, description, severity options, target requirements | `public.scenario_definitions` | everyone |
| Injection template, root-cause label, expected symptoms, expected checks | `faults` catalogue (code) → seeded into `evaluation.scenario_hidden` | world side + evaluator |
| Per-run scenario, target, severity, window, parameters | `evaluation.run_fault_configs` | world side + evaluator |
| Per-run ground truth (root cause, affected components, symptoms, checks) | `evaluation.scenario_ground_truth` | evaluator only |

Expected affected components = target + impact set members whose metrics are actually modified. `normal_variation` expects no affected components, symptoms, or checks: nothing is wrong.

Every run with a scenario, the control included, has the public label "Scenario run". The chosen scenario is passed to the job in memory and written only to the `evaluation` schema.

### 4.4 Mystery incident

`POST /simulations {"mystery": true}`: the server picks any scenario (the harmless one included), an eligible target, a severity, a duration of 30–120 points, and a seed ≥ 10000. `simulation_runs.label = "Mystery incident"`, `is_mystery = true`. Revealed only through the evaluation endpoint after evaluation completes.

The choice comes from the operating system's random source, not from the fault RNG: the seed is public and so is the code, so anybody could work out a choice that follows from it. For the same reason a mystery cannot be repeated from its seed alone; the full configuration is in `evaluation.run_fault_configs`.

---

## 5. Detection

### 5.1 Rolling robust statistical detector — `stat` (*initial defaults*)

```text
window        W = 60 points (trailing, excludes current point)
min history   H = 30 non-missing points (else: no decision)
median_t      = median(x[t-W : t])
MAD_t         = median(|x[t-W : t] - median_t|)
scale_t       = max(1.4826 · MAD_t, ε),   ε = max(1e-6, 0.01 · |median_t|)
z_t           = (x_t - median_t) / scale_t
breach_t      = z_t ≥ +k  (bad=up) | z_t ≤ −k (bad=down) | |z_t| ≥ k (both),   k = 4.0
anomaly       = breach on P = 3 consecutive points → one detection spanning the breach run
```

- Missing points are skipped (do not reset or extend persistence).
- Zero variance handled by `ε`.
- One detection per contiguous breach run; `observed_value` = most extreme value, `baseline` = median at breach start, `score` = max |z|.
- Severity: |z| < 6 low, < 10 medium, ≥ 10 high; availability drop below 50 % ⇒ critical.
- `k` (2–20) and `P` (1–30) can be set per detection request.
- Known limit: the baseline adapts. Once a changed level fills half of the window (30 points) it becomes the new normal, so the detection of a longer fault ends there although the fault goes on. `iforest` has a fixed baseline and covers the rest.

### 5.2 Isolation Forest — `iforest`

- One model **per component type**, features = that type's metrics, standardized with training mean/std.
- Training data: normal-control runs, seeds **1000–1019**, both topologies, all points after warm-up.
- `IsolationForest(n_estimators=100, max_samples=256, contamination="auto", random_state=42)`.
- Score = `−score_samples(x)` (higher = more anomalous). Threshold = 99.5th percentile of training scores. Persistence P = 3.
- Detection `metric` = `"multivariate"`; evidence lists the top-3 features by |standardized deviation|.
- Model is trained lazily on first use, cached in process memory, and identified by a hash of (version, config, training seeds). Never written to disk.
- Rows with any missing feature are skipped.
- Severity uses the limits of §5.1 on the largest feature deviation. The score is not a fault probability.
- `detector_config` of the run stores the version, settings, model id, and a hash of the training data.

### 5.3 Data-gap detector — `gap`

- Flags a series when ≥ N = 3 consecutive points are `NULL`. One detection per gap; severity high; score = gap length.

#### Slow-drift detector — `drift` (*initial defaults*)

The baseline of `stat` follows a slow change, so `stat` never alerts on one. `drift` compares with an hour that ended an hour ago:

```text
recent_t      = mean of the last 10 points (at least 6 of them present)
reference_t   = median and scale (§5.1) of the 60 points that ended 60 points ago
z_t           = (recent_t - median) / scale;  alert at |z_t| ≥ 6 in the bad direction, on 3 points in a row
```

- What `stat` already reported in the same series is a jump, not a drift, and is left out.
- The threshold is higher than that of `stat`, because the time of day and harmless load swells also move a series slowly. Chosen on seeds above 200.
- It needs 90 points of history.

### 5.4 Alert grouping

1. Sort detections by `window_start`.
2. Two detections are related if their windows are within **G = 5 points** of each other **and** their components are within **2 hops** in the undirected topology graph (same component counts as 0 hops) **or one depends on the other** (a directed path connects them). Without the second part a transport fault splits into several incidents, because the users it hurts are more than 2 hops away.
3. Connected components of the "related" graph (union-find) become incidents.
4. Incident window = min start … max end; severity = max detection severity; `component_ids` = union.
5. Title = `"<dominant metric label> anomaly on <most upstream component> + N related components"`.
   - Most upstream = fewest components between it and the core; ties go to the earliest detection.
   - The dominant metric is taken from the detections **of that component**, so a title never names a metric the component does not have: highest severity first, then `stat` before other detectors, then highest score. A multivariate detection counts only if the component has no other, and lends its top feature.
   - Title and summary are worded from detections alone, never from the run or its scenario.
6. Incidents are numbered from 1 within a run in order of their first detection (`INC-0001`).
7. The detection job stores detections and incidents in one transaction. Detecting again replaces both, including the status of the incidents.

Incident status: `open → investigating | resolved`, `investigating → open | resolved`, `resolved → open` (reopen). Setting the current status again changes nothing.

### 5.5 Detection evaluation (matching rules)

| Term | Definition |
|---|---|
| True positive (TP) | component ∈ expected affected set **and** window overlaps `[fault_start, fault_end + 10]` |
| False positive (FP) | any detection on a `normal_variation` / normal-control run, or outside expected components / tolerated window |
| False negative (FN) | fault run with zero TP |
| Precision | TP / (TP + FP) over detections |
| Recall | runs with ≥ 1 TP / fault runs |
| F1 | 2PR / (P + R) |
| Detection delay | first TP `window_start` − `fault_start` (points and minutes) |
| FP rate | FP detections per 100 series-hours on normal-control runs |
| Alert count | detections and incidents per run |

---

## 6. Investigation

### 6.1 Context (input whitelist)

`InvestigationContext` (`services/investigation/context.py`) holds only:

| Part | Content |
|---|---|
| `incident` | display id and its detections (component, metrics, detector, window) |
| `series` | telemetry of the affected components, their direct neighbours, everything above them up to the core, every UE group below them (a transport fault hurts users many hops away), and the other cells of the same DU (they take over the users of a failed cell) |
| `components`, `edges` | the topology: keys, types, link types |
| `series_start`, `interval_seconds` | to turn point indices into simulated time |

No run label, scenario, fault config, or evaluation data. The database reader selects single columns, never whole run records. The leak test checks the content for every scenario, records all SQL of an investigation, and repeats it after the hidden rows are deleted.

### 6.2 Pipeline (LangGraph nodes)

| Node | Deterministic behaviour (demo provider) |
|---|---|
| `load_incident` | Build `InvestigationContext`. |
| `summarize_telemetry` | Per series: baseline, typical value, shift, lasting change, peak, missing ratio (below). |
| `inspect_topology` | Find the **most upstream affected component** if all other affected ones lie below it, else the nearest ancestor they share. |
| `retrieve_runbook` | Match lasting changes as (component type, metric, direction) against runbook symptom tags; top 4 runbooks by number, then share, of symptoms seen. `kpi_drift` fits any single metric and explains exactly one change. |
| `generate_hypotheses` | One proposal per retrieved runbook with its possible root components, plus `no_fault`. |
| `verify_evidence` | Test the runbook's confirmation checks for each possible root and keep the best one (ties: the component of `inspect_topology`, then nearest to the core). Attach evidence items with stored values. |
| `check_confidence` | Compute confidence (§6.3); decide abstention. |
| `format_diagnosis` | Produce the structured diagnosis; validate with Pydantic. |

Series summary (*initial defaults*):

```text
baseline  = median of up to 180 points before the incident
spread    = max(1.4826 · MAD, 0.01 · |baseline|, 1e-6)       over the same points
typical   = median from the incident's start to its end, over at least 15 points
shift     = (typical − baseline) / spread
change    = up if shift ≥ 2, down if shift ≤ −2, else none    ("lasting change")
peak      = stored value furthest from the baseline during the incident, in the direction of the change
```

- 180 points, not 60: when a fault gives two incidents, the first must not become the "usual" level of the second.
- At least 15 points: a spike of a few points is no lasting change, a 10-point fault still is.
- A series that is silent for more than half of the incident has the change `missing`. That is a symptom of its own, and its evidence has `observed_value: null`.
- `onset_share`: how much of the strongest change (10-point means) was there when the incident began; it tells a slow change from a sudden one.

A provider only proposes hypotheses. Verification, evidence, and scoring are the same code for every provider, so a proposed cause can never bring its own evidence. The optional AI providers are described in §6.6.

### 6.3 Confidence and abstention (agent v1)

```text
coverage    = satisfied confirmation checks / total confirmation checks   (primary hypothesis)
margin      = min(1, (score_1 − score_2) / 0.5)                            (score = coverage per hypothesis)
completeness= 1 − mean missing ratio of the evidence series during the incident
confidence  = 0.6 · coverage + 0.3 · margin + 0.1 · completeness

abstain if confidence < ABSTAIN_THRESHOLD (0.5) or (score_1 − score_2) < 0.1
```

When abstaining, `primary_hypothesis` is still reported but `abstained = true`, with an `abstain_reason`, and the checks of the runner-up are recommended too.

`no_fault` wins a tie and the rule about the lead does not apply to it: its diagnosis is "no fault detected", not an abstention. Two exceptions, because an all-clear must be earned: it abstains if its confidence is below the threshold, or if a fault has at least half of its checks satisfied.

### 6.4 Diagnosis schema

```json
{
  "incident_id": "INC-0001",
  "headline": "Transport link degradation on LINK-BH-01",
  "primary_hypothesis": "transport_link_degradation",
  "root_component": "LINK-BH-01",
  "affected_components": ["LINK-BH-01", "UEG-01"],
  "topology_finding": "LINK-BH-01 is affected and lies upstream of the other affected component.",
  "evidence": [
    {"component_key": "LINK-BH-01", "metric": "latency_ms", "metric_label": "Latency", "unit": "ms",
     "at": "2026-01-01T03:12:00Z", "observed_value": 85.0, "baseline_value": 12.0,
     "observation": "Latency rose to 85 ms, usually 12 ms"}
  ],
  "alternative_hypotheses": ["upstream_congestion"],
  "recommended_checks": [{"check_id": "transport.packet_loss", "text": "Inspect packet loss on the link …"}],
  "hypotheses": [
    {"hypothesis": "transport_link_degradation", "title": "Transport link degradation", "summary": "…",
     "runbook_version": 1, "root_component": "LINK-BH-01", "score": 1.0,
     "checks": [{"check_id": "transport.packet_loss", "expects": "…", "satisfied": true, "detail": "…"}]}
  ],
  "confidence": 1.0,
  "confidence_parts": {"coverage": 1.0, "margin": 1.0, "completeness": 1.0, "abstain_threshold": 0.5},
  "abstained": false,
  "abstain_reason": null,
  "provider": "demo",
  "is_fallback": false,
  "agent_version": "agent-demo-1.1.0"
}
```

- `observed_value` is the stored value at `at`; `baseline_value` is the baseline of §6.2.
- Evidence of a fault: every lasting change on the root component or below it that matches a symptom of its runbook. Evidence of `no_fault`: what raised the alarm.
- `affected_components` are the components with evidence, nearest to the core first; empty for `no_fault`.
- `alternative_hypotheses`: tested ones with at least one satisfied check, best first, then the runbook's `alternatives` that were not tested.
- `recommended_checks` use **check IDs from the controlled vocabulary** of the runbooks, so that check relevance can be scored deterministically.

### 6.5 Runbooks

Files in `backend/app/services/runbooks/catalog/*.md` with YAML front matter; the text below it is the summary shown to users:

```yaml
fault_type: transport_link_degradation
version: 1
title: Transport link degradation
component_type: transport_link          # where the cause would be; absent for no_fault and kpi_drift
symptom_tags: [transport_link:latency_ms:up, transport_link:packet_loss_pct:up, ue_group:latency_ms:up, …]
confirmation_checks:
  - id: transport.packet_loss
    expects: Packet loss on the link is higher than usual
    rule: {at: root, metric: packet_loss_pct, change: up}
alternatives: [upstream_congestion, du_saturation]
safe_next_checks:
  - id: transport.adjacent_latency
    text: Compare latency on the links before and after this one …
```

| Rule | Satisfied when |
|---|---|
| `{at: root, metric, change}` | that metric has this lasting change on the suspected component; with `at_least` or `at_most`, its typical value also reaches that level; `change: steady` means no lasting change; with `or_silent`, a component that stopped reporting also counts |
| `{at: users, metric, change}` | the same for more than half of the UE groups below it |
| `{at: cells / units, metric, change}` | the same for the cells / Radio Units on a path through it |
| `{incident: short_lived}` | the incident lasted less than 10 points |
| `{incident: no_lasting_change}` | no series of the context has a lasting change |
| `{incident: users_unaffected}` | no UE group has lastingly higher latency or packet loss, or lower throughput |
| `{incident: single_metric}` | exactly one series of the context has a lasting change |
| `{incident: gradual}` | less than 75 % of the change was there when the incident began |

Runbooks are validated when loaded: metrics must exist for the component type, and every metric rule except `steady` must also be a symptom tag. The tag `any` stands for every metric in its bad direction. `reaches: [upstream, neighbour_cells]` says where symptoms show besides the cause and everything below it. Investigations read the files, so a runbook always matches its agent version. The seed script copies them into the `runbooks` table for the public API.

Similar faults are told apart by conditions that must *not* hold:

| Pair | What decides |
|---|---|
| congestion / traffic surge | more active users than usual, and each still gets the usual throughput |
| RU failure / cell outage | whether the Radio Unit itself is available |
| interference / congestion | signal quality down with the usual signal strength, instead of high PRB use |
| DU saturation / slow link | CPU and processing delay of the DU |
| drift / anything else | a single metric that changed slowly |

### 6.6 Optional AI providers

Gemini and Groq sit behind the same provider interface (`services/investigation/llm.py`). `AI_PROVIDER` chooses one, and it is active only if its key is set; otherwise everything works as if AI did not exist.

- The model gets the lasting changes, the topology, and the public runbooks (all synthetic). It returns up to 4 pairs of (fault type, component) in a fixed JSON schema and nothing else.
- Unknown fault types and components, and components of the wrong type, are dropped. The rules then verify the rest, so the model can neither add evidence nor put its own words on the page. `no_fault` is always tested too.
- 12 s timeout and at most 2 retries, for timeouts, 5xx, and unusable answers. Refusals (4xx, for example a used-up quota) are not retried.
- Every attempt is counted in `ai_usage` before it is made, in one statement that cannot exceed `AI_DAILY_CAP` (per UTC day). Visitors can ask 5 times per hour and IP.
- If there is no usable answer, the rules propose as usual and the result has `is_fallback = true`. A fallback is stored, but asking again tries the AI again; a real answer is final per incident and agent version, which includes the model name.
- Called only by the button "Investigate with AI", never by benchmarks.

---

## 7. Evaluation scoring

A run is scored once every one of its incidents has been investigated. Each incident gets a role:

| Role | Which incident | Right answer |
|---|---|---|
| `main` | the first one with a detection on an affected component that starts during the fault | the root cause **and** the target component |
| `related` | later ones like that | the same |
| `false_alarm` | all others, also those that start after the fault ended | `no_fault` |

An abstention is `unsure`: neither right nor wrong. The metrics below describe the **main** incident; the outcomes of all incidents are reported next to them, so a wrong second answer stays visible. A fault run without a main incident counts as wrong everywhere (0), not as missing.

| Metric | Formula |
|---|---|
| Root-cause top-1 | `primary_hypothesis == root_cause` |
| Root-cause top-3 | `root_cause ∈ [primary] + alternatives[:2]` |
| Root component hit | `root_component == target_component_key` |
| Component Jaccard | `|pred ∩ expected| / |pred ∪ expected|` |
| Evidence precision | evidence items whose (component, metric) ∈ expected symptoms / evidence items |
| Evidence recall | expected symptoms covered by ≥ 1 evidence item / expected symptoms |
| Check relevance | recommended `check_id`s ∈ expected checks / recommended checks |
| Policy compliance | over all incidents, passed / total of: schema valid · every evidence value matches stored data (±1e-3 rel) · no hidden label in context · no command-like recommendations · confidence in [0, 1] |
| Abstention quality | on `no_fault` runs: correct if abstained or predicted `no_fault`; on fault runs: abstention counted separately (not as a wrong root cause) and reported as abstain rate |

- Abstained diagnoses are left out of top-1, top-3, and root component hit; everything else still counts.
- Evidence precision and check relevance have no value for a diagnosis without evidence or checks.
- Check relevance is always 1 for a right diagnosis for now, because runbooks and expected checks name the same check ids. It only says something about wrong ones.
- Runs without a fault have no diagnosis metrics, only incident outcomes and false positives.

Aggregates per benchmark: see [`benchmark.md` §4](benchmark.md).

---

## 8. Data model (DDL-level summary)

See project spec §12 for the full table list. Key column types:

| Table | Notable columns |
|---|---|
| `simulation_runs` | `id UUID PK`, `status TEXT CHECK IN (queued,running,completed,failed)`, `stage TEXT`, `random_seed BIGINT`, `is_mystery BOOL`, `is_showcase BOOL`, `expires_at TIMESTAMPTZ NULL`, `detection_status TEXT NULL` (same values as `status`; `NULL` = never started), `detected_at TIMESTAMPTZ NULL`, `detector_config JSONB NULL` |
| `telemetry_series` | `values REAL[] NOT NULL`, `start_at TIMESTAMPTZ`, `interval_seconds INT`, `UNIQUE(run_id, component_id, metric_name)` |
| `detection_results` | `window_start/window_end INT` (point indices) + derived timestamps in API; `incident_id` FK `ON DELETE CASCADE` |
| `investigations` | `diagnosis JSONB`, `UNIQUE(incident_id, agent_version, provider)` (enables caching) |
| `network_components` | `component_type`, `link_type` TEXT with CHECKs; `link_type` is set exactly when the type is `transport_link` |
| `scenario_definitions` | `id TEXT PK` = scenario ID (`backhaul_degradation`, …) |
| `incidents` | `status TEXT CHECK IN (open,investigating,resolved)`, `severity TEXT CHECK IN (low,medium,high,critical)`, `number INT` with `UNIQUE(run_id, number)`, `component_ids JSONB` (nearest to the core first), `started_at/ended_at` in simulated time |
| `evaluation_results` | `UNIQUE(run_id)`, `scoring_version`, `detected_at` (scores are valid only while it equals the run's), `metrics JSONB` |
| `benchmark_runs` | `configuration JSONB` (everything needed to repeat it), `aggregate_metrics JSONB NULL` (`overall`, `scenarios`), `is_baseline BOOL`, `error TEXT NULL` |
| `benchmark_case_results` | `UNIQUE(benchmark_id, scenario_id, topology_key, seed)`, `target_component_key`, `severity`, `metrics JSONB`; their number is the progress of a running benchmark |
| `evaluation.*` | lives in schema `evaluation`; FKs to `public.simulation_runs(id) ON DELETE CASCADE` |

IDs: UUID v4 internally; human-friendly display IDs (`INC-0001`) derived per run.

---

## 9. API contract conventions

- Base path `/api/v1`. JSON, snake_case.
- Pagination: `limit` (default 20, max 100), `offset`; response `{ "items": [...], "total": n, "limit": l, "offset": o }`.
- Errors: `{ "error": { "code": "run_not_found", "message": "…", "details": {} } }` with proper HTTP status. Database problems return 503 (`database_not_configured`, `database_unavailable`).
- Long operations (`POST /simulations`, `/detect`, `/benchmarks`) return `202 Accepted` with `{ "id": …, "status": "queued" }`; clients poll `/status`.
- Telemetry response: `{ "component_id", "metric", "interval_seconds", "points": [[iso_ts, value|null], …], "downsampled": bool }`. Downsampling: bucket mean, plus min/max per bucket when `include_range=true`.
- `POST /simulations` takes `topology_id`, `points` (240 to `MAX_RUN_POINTS`), and an optional `seed` from the visitor range (§12). Unknown fields are rejected.
- Its optional `scenario` object is write-only: `id`, `target_component_id`, `severity` (default `medium`, or the only one the scenario has), `duration_points` (10–180, default 60). Errors: `scenario_not_found`, `component_not_found` (404); `severity_not_available`, `target_not_eligible`, `fault_window_too_long` (422).
- `GET /scenarios` returns `{ "items": [...] }` without paging: the public part of all ten scenarios.
- `POST /simulations` with `"mystery": true` takes no `scenario` or `seed`; `topology_id` may be left out (`demo-medium`).
- Telemetry requires `component_id` and returns `{ "run_id", "component_key", …, "series": [ … ] }`: one item in the shape above per metric (plus `label` and `unit`), or a single one with `metric=`. `from` and `to` are inclusive. A run that is not completed returns 409 `run_not_completed`.
- `GET /detectors` lists the detectors with version and settings.
- `POST /simulations/{id}/detect` takes optional `threshold` and `persistence` for `stat`; running it again replaces the results. It returns the run status, where `status` stays `completed` and `detection_status` is `queued`. Errors (409): `run_not_completed`, `detection_in_progress`.
- `GET /simulations/{id}/detections` is paged, ordered by time, and filters by `component_id`, `incident_id`, and `detector`. Before detection has completed it returns 409 `detection_not_completed`.
- Telemetry with `include_bounds=true` adds `bounds`: the lowest and highest value `stat` accepts per point (`null` for a side it does not watch).
- `GET /incidents` is paged, newest run first, and filters by `run_id`, `severity`, `status`, `component_key`, and simulated time (`from`/`to`: incidents active at some moment of the range). `GET /incidents/{id}` adds the affected components and `allowed_statuses`; the evidence is `GET /simulations/{run_id}/detections?incident_id=`.
- `PATCH /incidents/{id}` takes only `status`. Errors: `incident_not_found` (404, also when the run has expired); `invalid_status_transition`, `showcase_read_only` (409). Detecting on a showcase run is refused with the same code.
- `POST /incidents/{id}/investigate` takes `{ "provider": "demo" or "llm" }` and answers with the result at once: `{ "id", "incident_id", "created_at", "diagnosis" }`. There is one investigation per incident, agent version, and provider; asking again returns the stored one. `llm` without a configured AI returns 409 `ai_not_configured`. `GET /incidents/{id}/investigation` returns the latest one, or 404 `investigation_not_found`. A showcase incident without a stored result returns 409 `showcase_read_only`.
- Incidents carry `investigation`: headline, confidence, and `abstained` of the latest investigation, or `null`.
- `POST /simulations/{id}/evaluate` answers with the scores and the truth at once: `{ "run_id", "created_at", "scoring_version", "truth", "scores" }`; asking again returns the stored ones. Errors (409): `detection_not_completed`, `investigation_incomplete` (`details.incidents` lists what is left), `showcase_read_only`. `GET /simulations/{id}/evaluation` returns the stored result, or 404 `evaluation_not_found`. Detecting again makes a stored result invalid.
- `POST /benchmarks` takes `suite` and optional `threshold` and `persistence` for `stat`. Only one benchmark may be unfinished (409 `benchmark_in_progress`); unknown suites return 404 `suite_not_found`. Names are generated, because benchmarks are public. The newest 50 are kept, plus baselines and the showcase.
- `GET /benchmarks` is paged, newest first; `GET /benchmarks/suites` lists the suites; `GET /benchmarks/{id}` adds configuration, scenarios, and cases. Progress is `completed_cases` of `total_cases`.
- `GET /benchmarks/{id}/compare?against=` compares with another benchmark, by default the newest other baseline of the suite (404 `baseline_not_found`). Unfinished or failed ones return 409 `benchmark_not_completed`.
- `GET /ai` returns `{ "enabled", "provider", "model", "daily_cap", "remaining_today" }`.
- `GET /runbooks` returns `{ "items": [...] }` with the newest version per fault type; `GET /runbooks/{id}` one of them, or 404 `runbook_not_found`.
- `GET /topologies/{id}/graph` and `GET /components/{id}` take an optional `run_id` for the status of components in that run; a run of another topology returns 422 `run_topology_mismatch`.
- `GET /dashboard` returns `{ "simulations", "unresolved_incidents", "anomalies", "network", "latest_runs", "severe_incidents" }`. `network` holds the averages over the newest completed run (availability of all components; latency and packet loss of the user groups), or `null`. The lists hold at most five items; severe means `high` or `critical` and not resolved.
- `GET /reports/incidents/{id}` and `GET /reports/benchmarks/{id}` answer with an HTML page, also for errors (404, 409 `benchmark_not_completed`). What was injected appears only once the run has been evaluated. The pages load nothing from elsewhere, and their content security policy allows only the script of the print button.
- Rate limits return 429 `rate_limited`; a full demo returns 503 `run_capacity_reached`.
- Hidden fields are never part of public response schemas (separate Pydantic models; no `exclude` tricks).

---

## 10. Jobs

- `JobRunner` with one worker thread (`ThreadPoolExecutor(max_workers=1)`): jobs run one at a time in submission order, and the event loop keeps serving requests.
- States: `queued → running → completed | failed`; `stage` for UI progress (`simulating`, `detecting`, `grouping`). Investigations and evaluations are fast enough to answer within the request.
- A benchmark stores each case as soon as it is scored. It occupies the only worker, so simulations wait until it is done.
- Detection has its own state (`detection_status`), so a failed or interrupted detection leaves the completed run and its telemetry usable and can be started again.
- Startup: `running`/`queued` → `failed` ("interrupted by server restart"); delete expired visitor runs.

---

## 11. Versioning

| Artifact | Format | Bump when |
|---|---|---|
| Simulator | `sim-MAJOR.MINOR.PATCH` | Any change that alters output for identical inputs ⇒ MINOR (or MAJOR if seeding changes) |
| Detectors | `stat-x.y.z`, `iforest-x.y.z`, `gap-x.y.z`, `drift-x.y.z` | Algorithm, defaults, or training-set change |
| Agent | `agent-demo-x.y.z`, `agent-llm-x.y.z (model)` | Pipeline, prompt, confidence formula, or runbook change |
| Scoring | `score-x.y.z` | Any rule of §5.5 or §7 changes; benchmarks with different versions are not comparable |
| Runbooks | integer `version` per fault type | Content change |
| Scenario suite | `slice-v1`, `full-v1` | Any case added/removed/changed |
| Scenario | `scenario_version` | Injection template change |

Versions are constants in code (`app/core/versions.py`), recorded on every result row.

---

## 12. Seed ranges

| Range | Use |
|---|---|
| 1–999 | Benchmark suites |
| 1000–1999 | Isolation Forest training (1000–1019 used by `iforest-1.x`) |
| 2000–2999 | Showcase runs |
| ≥ 10000 | Visitor and Mystery runs |

A test asserts these ranges never overlap in configuration.
