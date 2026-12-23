# Benchmark Methodology — RANOps AI

| | |
|---|---|
| Purpose | Defines benchmark suites, metrics, procedure, and regression rules; holds the results log. |
| Formulas | Metric definitions live in [`system_design.md` §5.5 and §7](system_design.md); this file references them. |
| Honesty rule | **No invented or estimated numbers.** Results enter the log only from a completed, reproducible benchmark run with all versions recorded. Synthetic-data results never imply real-network accuracy. |

---

## 1. What is benchmarked

| Stage | Question | Key metrics |
|---|---|---|
| Detection | Do detectors flag injected faults quickly without flooding normal runs? | precision, recall, F1, FP rate, detection delay, alert count |
| Grouping | Do detections collapse into the right number of incidents? | incidents per fault run, incidents per normal run |
| Investigation | Is the diagnosis right, grounded, and appropriately humble? | root-cause top-1/top-3, root component hit, component Jaccard, evidence P/R, check relevance, policy compliance, abstention quality |

---

## 2. Suites

Suites are immutable once published; any change creates a new version.

| Suite | Scenarios | Topologies | Seeds | Cases | Where it runs |
|---|---|---|---|---|---|
| `slice-v1` | backhaul_degradation, cell_congestion, normal_variation | demo-small, demo-medium | 1–5 | 3 × 2 × 5 = **30** | server (UI) |
| `full-v1` | all 10 | demo-medium | 1–3 | 10 × 1 × 3 = **30** | server (UI) |
| `full-v1-extended` | all 10 | demo-small, demo-medium | 1–10 | 10 × 2 × 10 = **200** | local CLI only |

Case parameters:
- Severity: cycles `low → medium → high` by seed (`seed % 3`), so each suite covers all severities. `cell_outage` has only one.
- Target: first eligible component by key order for the scenario, rotated by seed among eligible components.
- Duration: default (360 points, fault window 60 points starting at point 180).
- Seeds are from the **benchmark range 1–999** and never overlap training (1000–1999) or showcase (2000–2999).

---

## 3. Procedure

1. Choose suite + detector versions + agent version (+ provider; `demo` by default).
2. For each case: regenerate telemetry in memory (world side) → detect → group → investigate (observer side, telemetry only) → score (evaluator).
3. Store `benchmark_case_results` per case and `aggregate_metrics` on `benchmark_runs`. **No telemetry is stored.**
4. Record: suite version, simulator version, detector versions + configs, agent version, provider/model, seeds, matching rules, start/end timestamps, git commit SHA.
5. Compare against the baseline benchmark (§5).

On the server: Benchmarks page or `POST /benchmarks`. The threshold and persistence of `stat` can be changed; everything else is fixed by the versions.

Local CLI, in memory and without a database:

```powershell
cd backend
python -m scripts.benchmark                      # slice-v1
python -m scripts.benchmark --suite full-v1
python -m scripts.benchmark --first-seed 101     # same cases, seeds nobody tuned on
python -m scripts.benchmark --threshold 3        # other detector settings
python -m scripts.benchmark --save-as-baseline   # stores it in DIRECT_DATABASE_URL as the baseline
```

`full-v1-extended` follows in Phase 10.

LLM providers are **not** used in server benchmarks (quota protection). If an LLM benchmark is run locally, record the model name and date — results are not reproducible across model updates.

---

## 4. Aggregation

- Per-case metrics → mean per scenario → mean over scenarios (macro average, so every scenario weighs equally).
- Detection precision, recall, F1, and FP rate are taken over all runs together (micro average): a run without detections has no precision of its own.
- Metrics without a value (nothing to judge) are left out of the mean.
- Detection delay: median and p90 over detected fault cases.
- Abstention: abstain rate over fault cases. False alarms are reported as dismissed (`no_fault` or abstained) out of all.
- Normal-control cases (`normal_variation`) feed FP rate and abstention quality; they are excluded from root-cause accuracy.

---

## 5. Regression rules

A comparison flags a **regression** when, against the baseline on the same suite version:

| Metric | Regression if |
|---|---|
| Root-cause top-1 | drops by > 5 percentage points |
| Detection recall | drops by > 5 pp |
| FP rate | rises by > 20 % relative |
| Median detection delay | rises by > 2 points |
| Evidence precision | drops by > 5 pp |
| Policy compliance | any value < 1.0 (always a regression) |

- A metric that loses its value (for example because every diagnosis abstained) is a regression.
- An FP rate above 0 after a baseline of 0 is a regression.
- Metrics without a rule are shown, but never flagged.
- Comparisons across different suites or scoring versions are allowed, but labelled "not comparable" and never flagged.

Baseline = the most recent benchmark marked `baseline` for that suite. Only `scripts.benchmark --save-as-baseline` creates one, after a review of the results.

---

## 6. Version registry

Keep in sync with `backend/app/core/versions.py`.

| Component | Current version | Changed in | Change summary |
|---|---|---|---|
| Simulator | `sim-1.0.0` | Phase 2 | First version: fault-free telemetry |
| Statistical detector | `stat-1.0.0` | Phase 4 | First version |
| Isolation Forest | `iforest-1.0.0` | Phase 4 | First version, model id `f36d70f5da73e418` |
| Data-gap detector | `gap-1.0.0` | Phase 4 | First version |
| Slow-drift detector | `drift-1.0.0` | Phase 8 | First version |
| Agent (demo) | `agent-demo-1.1.0` | Phase 8 | Runbooks for all ten scenarios, wider context, missing data as a symptom |
| Agent (AI) | `agent-llm-1.0.0` | Phase 8 | First version; never used in benchmarks |
| Scoring | `score-1.1.0` | Phase 8 | Evidence may be "nothing reported"; hidden labels are matched as whole words |
| Suites | `slice-v1`, `full-v1` | Phase 8 | `full-v1` defined in code |

---

## 7. Results log

| Date | Benchmark ID | Suite | Sim | Detectors | Agent | Commit | Top-1 | Top-3 | Det. recall | Det. precision | FP rate /100 sh | Median delay (pts) | Evidence P / R | Policy | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-23 | — (local script) | `slice-v1` | `sim-1.0.0` | `stat-1.0.0`, `iforest-1.0.0`, `gap-1.0.0` | — | d0f061d | — | — | 1.000 | 0.973 | 0.043 | 0 | — | — | Detection only, `python -m scripts.measure_detection`; precision over all detections (178 TP, 5 FP); see §8 for the split |
| 2026-12-23 | — (local) | `slice-v1` | `sim-1.0.0` | `stat-1.0.0`, `iforest-1.0.0`, `gap-1.0.0` | `agent-demo-1.0.0` | 6191ea8 | 1.000 | 1.000 | 1.000 | 0.973 | 0.043 | 0 | 1.000 / 0.923 | 1.000 | `python -m scripts.benchmark`, `score-1.0.0`. Top-1 covers the first incident per fault; 26 of all 27 incidents are right, see §8 |
| 2026-12-23 | — (local) | `slice-v1` | `sim-1.0.0` | `stat-1.0.0`, `drift-1.0.0`, `iforest-1.0.0`, `gap-1.0.0` | `agent-demo-1.1.0` | c2911e6 | 1.000 | 1.000 | 1.000 | 0.973 | 0.043 | 0 | 1.000 / 0.923 | 1.000 | `score-1.1.0`. Same 26 of 27 incidents right as before |
| 2026-12-23 | — (local) | `full-v1` | `sim-1.0.0` | as above | `agent-demo-1.1.0` | c2911e6 | 0.926 | 0.926 | 0.926 | 0.937 | 0.112 | 0 | 1.000 / 0.849 | 1.000 | `score-1.1.0`. First run of this suite; 39 of 41 incidents right, 2 of 27 faults not noticed, see §8 |

---

## 8. Experiment notes

Use this section for documented tuning experiments (e.g., changing `k` from 4.0 to 3.5). Each note: hypothesis → change → suite → before/after (from the results log) → decision → version bump.

### 2026-12-23 — First detection numbers (`slice-v1`, commit d0f061d)

Per detector, all 30 cases (20 fault runs, 10 `normal_variation` runs):

| Detector | TP | FP | Precision | Recall | F1 | FP rate /100 sh | Detections per run |
|---|---|---|---|---|---|---|---|
| all | 178 | 5 | 0.973 | 1.000 | 0.986 | 0.043 | 6.1 |
| `stat` | 110 | 2 | 0.982 | 1.000 | 0.991 | 0.022 | 3.7 |
| `iforest` | 68 | 3 | 0.958 | 0.900 | 0.928 | 0.022 | 2.4 |
| `gap` | 0 | 0 | — | 0.000 | — | 0.000 | 0.0 |

- `gap` finds nothing because no scenario of this suite drops telemetry; `ru_failure` does since Phase 8.
- `iforest` misses 2 of 10 congestion runs; `stat` finds all of them.
- The false positive rate rests on two alarms in ten runs, so it is a rough value.
- The scores are high because injected faults start abruptly and stand out clearly from synthetic noise. They say nothing about real networks.
- Same cases with seeds 101–105 (`--first-seed 101`): precision 0.993, recall 1.000, no false alarm on normal runs. `iforest` alone misses 4 of 10 congestion runs there.

### 2026-12-23 — Grouping: hops only, or also dependency

- Hypothesis: a backhaul fault splits into several groups, because the affected UE groups are more than 2 hops from the link.
- Change: components are also related when one depends on the other (system_design §5.4).
- Checked on seeds 101–105, because the rule was chosen while looking at seeds 1–5. Mean groups per run: backhaul 3.2 → 1.0, congestion 1.2 → 1.2, normal 0 → 0. The old rule was measured with a temporary script that is not in the repo.
- Decision: adopted before the first release, so no version bump.

### 2026-12-23 — First diagnoses (`agent-demo-1.0.0`, commit f63d382)

`python -m scripts.measure_investigation` (replaced by `scripts.benchmark` in Phase 7): every incident of the cases is diagnosed, and is right if both the cause and the root component are. The full scoring (evidence, checks, abstention) comes with Phase 7. An incident outside the fault window or its components counts as a false alarm, where `no_fault` is right.

| Cases | Backhaul incidents right | Congestion incidents right | False alarms right | Unsure |
|---|---|---|---|---|
| `slice-v1` (seeds 1–5) | 10 of 10 | 11 of 12 | 5 of 5 | 0 |
| seeds 101–105 | 10 of 10 | 12 of 12 | — | 0 |
| seeds 10001–10045 | 90 of 90 | 99 of 103 | 20 of 20 | 0 |

- The rules were chosen on seeds 201–215 only (30 of 30 backhaul, 36 of 37 congestion, 3 of 3 false alarms, 1 unsure).
- All 5 wrong answers are "no fault" for a second, smaller congestion incident that starts in the last third of the fault (points 222–238 of 180–239). The first incident of the same run was diagnosed correctly.
- Only two kinds of fault exist so far and they look very different, so these numbers say little about telling similar faults apart. That starts with Phase 8.

### 2026-12-23 — First full benchmark (`slice-v1`, `score-1.0.0`, commit 6191ea8)

| Metric | Seeds 1–5 | Seeds 101–105 |
|---|---|---|
| Root cause and root component right (first incident per fault) | 20 of 20 | 20 of 20 |
| All incidents right | 26 of 27 | 22 of 22 |
| Component Jaccard, evidence precision, policy compliance | 1.000 | 1.000 |
| Evidence recall | 0.923 | 0.873 |
| Detection precision / recall | 0.973 / 1.000 | 0.993 / 1.000 |

- The wrong one is known from Phase 6: a second, short incident late in a congestion fault is judged "no fault". Top-1 alone would hide it.
- Evidence recall is below 1 only because the throughput drop of UE groups goes unmentioned: always at low severity, and in half of the medium backhaul symptoms (seeds 1–5).
- Everything near 1.000 means the suite is easy: two very different faults with abrupt starts. It can show regressions, but hardly any progress. Phase 8 adds faults that look alike.

### 2026-12-23 — Do the regression rules notice worse settings?

- Change: the settings of `stat`, against the baseline (threshold 4, 3 points in a row). Suite `slice-v1`.

| Settings | Top-1 | Evidence precision | Detection precision | FP rate /100 sh | Flagged |
|---|---|---|---|---|---|
| 4, 3 points (baseline) | 1.000 | 1.000 | 0.973 | 0.043 | — |
| 3, 3 points | 1.000 | 1.000 | 0.974 | 0.065 | FP rate |
| 2, 1 point | 0.000 | 0.114 | 0.033 | 153.42 | top-1, evidence precision, FP rate |

- With threshold 2 every fault is detected, but the noise merges into incidents of about 330 of the 360 minutes (seeds 1 and 2), and no fault is diagnosed right.
- With threshold 3 the flag rests on three false alarms instead of two in ten runs: the rule works, the evidence is thin.
- Decision: the defaults stay, so no version bump.

### 2026-12-23 — All ten scenarios (`full-v1`, `score-1.1.0`, commit c2911e6)

| Metric | Seeds 1–3 | Seeds 101–103 |
|---|---|---|
| Faults noticed | 25 of 27 | 26 of 27 |
| Root cause and root component right (first incident per fault) | 25 of 27 | 25 of 27, 1 abstained |
| All incidents right | 39 of 41 | 30 of 31, 1 unsure |
| Component Jaccard | 0.867 | 0.847 |
| Evidence precision / recall | 1.000 / 0.849 | 1.000 / 0.825 |
| Detection precision / recall | 0.937 / 0.926 | 0.989 / 0.963 |
| Policy compliance | 1.000 | 1.000 |

- The rules and the drift detector were chosen on seeds above 200 only.
- In both columns every fault that is not diagnosed right has low severity: radio interference and KPI drift on seeds 1–3 (neither noticed), and the same two on seeds 101–103 (interference noticed, but the answer is "not sure"). No noticed fault got a wrong first diagnosis.
- Low interference (−4 dB, −10 % throughput) stays within the noise of the cell. A low drift is as large as a harmless load swell, so finding it would mean more false alarms.
- 10 of the 12 false alarms are the same one: a harmless blip on CU-01 in seed 1, which every scenario with that seed contains. Three normal runs are far too few for a reliable false alarm rate; `slice-v1` has ten.
- The two wrong incidents are later ones of a fault whose first incident was right. They were judged "no fault", as known from `slice-v1`.
- The scores are still high because each fault leaves its own clean pattern in synthetic data, and the runbooks were written by somebody who knows the injected patterns. They say nothing about real networks.

### 2026-12-23 — A detector for slow drifts

- Hypothesis: `stat` cannot see a slow change, because its baseline follows it.
- Change: new detector `drift` (system_design §5.3), and larger drifts in the scenario (4 / 8 / 12 instead of 1.5 / 3 / 5 σ).
- Drifts found in 23 runs each (`demo-medium`, seeds 201–223, a different component per seed, 60-point window):

| | Low | Medium | High |
|---|---|---|---|
| Planned sizes, with `drift` | 0 | 0 | 1 |
| New sizes, without `drift` | 0 | 3 | 5 |
| New sizes, with `drift` | 0 | 19 | 21 |
| New sizes, with `drift`, cells only | 0 | 15 | 20 |

- `drift` raised no alarm in 23 `normal_variation` runs with the same seeds (`stat` and `iforest` one each).
- These are the seeds the detector was tuned on, so the numbers are optimistic.
- Decision: adopted. A low drift is not found, on purpose.
