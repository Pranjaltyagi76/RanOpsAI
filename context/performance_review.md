# Performance Review — RANOps AI

| | |
|---|---|
| Purpose | Performance and resource budgets that keep the app inside free tiers, how to measure them, and a log of real measurements per phase. |
| Rule | **Only record numbers you measured.** Leave "TBD" until then. Every entry names the commit SHA, environment, and command used. |
| Related | Budgets come from [`../requirement.md` §4](../requirement.md) and [`deployment.md` §6](deployment.md). |

---

## 1. Budgets

| ID | Area | Budget | Hard limit (why) | Measured in phase |
|---|---|---|---|---|
| PB-01 | Backend idle memory (RSS) | < 250 MB | ~512 MB Render free instance | 0 |
| PB-02 | Backend peak memory, full workflow | < 400 MB | ~512 MB (OOM kill) | 4, 7, 10 |
| PB-03 | App startup (process start → `/health` 200), local | < 10 s | Render cold start adds to this | 0 |
| PB-04 | Render cold start (first request after sleep) | observe only (~30–60 s expected) | platform-controlled | 0, 11 |
| PB-05 | Default run simulate + persist (`demo-medium`) | < 5 s on free instance | user waiting | 2 |
| PB-06 | Detection (stat + gap + iforest) on default run | < 8 s on free instance (excluding first iforest training) | user waiting | 4 |
| PB-07 | Isolation Forest first training | < 15 s on free instance | first detection after cold start | 4 |
| PB-08 | Deterministic investigation | < 2 s | user waiting | 6 |
| PB-09 | Benchmark `slice-v1` (30 cases) | < 3 min on free instance | job blocks the single job slot | 7 |
| PB-10 | Warm read endpoints p95 (server time, `X-Process-Time`) | < 300 ms | UX | 2, 10 |
| PB-11 | Telemetry chart response (gzip) | < 100 KB | bandwidth, UX | 2 |
| PB-12 | DB size per default `demo-medium` run | < 0.5 MB | Neon 1 GB | 2, 4 |
| PB-13 | Total DB size | < 300 MB | Neon 1 GB (writes fail when full) | monthly |
| PB-14 | Neon compute | < 60 CU-h by mid-month | 100 CU-h/month | monthly |
| PB-15 | Frontend initial JS (gzip) | < 300 KB | load time | 0, 9 |
| PB-16 | Frontend LCP (warm backend, desktop) | < 2.5 s | UX | 9 |

---

## 2. How to measure

### Backend memory and CPU in a free-instance-like container
```powershell
docker build -t ranops-api ./backend
docker run --rm -p 8000:8000 --memory=512m --cpus=0.1 --env-file backend/.env ranops-api
docker stats --no-stream            # in another terminal: MEM USAGE while exercising the workflow
```
`--cpus=0.1` approximates a low-CPU free instance; treat results as indicative, then confirm on Render Metrics.

### In-process peak memory
Log `resource.getrusage(resource.RUSAGE_SELF).ru_maxrss` (Linux, KB) at the end of each job.

### Timing
- Every response carries `X-Process-Time` (ms) and it is logged → compute p50/p95 from logs.
- Jobs log `stage`, duration, and series count.
- Quick check: `curl -s -o NUL -w "%{time_total}\n" <url>` (PowerShell: use `curl.exe`).

### Database size
```sql
SELECT pg_size_pretty(pg_database_size(current_database()));
SELECT relname, pg_size_pretty(pg_total_relation_size(relid))
FROM pg_catalog.pg_statio_user_tables ORDER BY pg_total_relation_size(relid) DESC LIMIT 10;
-- per run:
SELECT pg_size_pretty(sum(pg_column_size(t.*))::bigint) FROM telemetry_series t WHERE run_id = :run_id;
```

### Frontend
- `npm run build` prints chunk sizes (gzip); add `rollup-plugin-visualizer` temporarily if a chunk is large.
- Chrome DevTools → Lighthouse (desktop) on the Vercel URL with the backend warm.

---

## 3. Known risks and mitigations

| Risk | Mitigation |
|---|---|
| scikit-learn + NumPy + pandas + LangGraph imports push idle memory up | Lazy-import inside the functions that need them; avoid pandas in hot paths |
| Isolation Forest training on cold start | Small `max_samples=256`, 20 training runs, train lazily once per process |
| CPU-bound job blocks the event loop | Run in a worker thread; single job slot |
| Large telemetry payloads | Server-side downsampling + GZip |
| DB growth | Series arrays, no benchmark telemetry, TTL cleanup, `MAX_VISITOR_RUNS` |
| Neon never sleeping | `/health` without DB; frontend polls only while a job is active; the dashboard loads once per visit |
| Frontend bundle bloat (React Flow, Recharts) | Route-level `lazy()` code splitting |

---

## 4. Review checklist (run at the end of every phase)

- [ ] New code paths import heavy libraries lazily.
- [ ] No per-point DB rows; no N+1 queries (check SQL logs for loops).
- [ ] New list endpoints paginated; new telemetry endpoints downsample.
- [ ] Jobs release memory (no module-level caches of run data; only the iforest model is cached).
- [ ] Budgets touched by this phase measured and logged below.
- [ ] Regressions vs the previous entry explained or fixed.

---

## 5. Measurement log

| Date | Phase | Commit | Environment | Budget ID | Result | Pass? | Notes |
|---|---|---|---|---|---|---|---|
| 2026-11-20 | 0 | 12d3ca0 | local-windows (no Docker) | PB-01 | 78 MB working set, idle uvicorn | ✅ | Indicative only; re-measure in Docker 512m / on Render |
| 2026-11-20 | 0 | 12d3ca0 | local-windows | PB-03 | `import app.main` ≈ 1.2–1.3 s | ✅ | Import time only, not full process start |
| 2026-11-20 | 0 | 12d3ca0 | local build | PB-15 | 112 KB gzip main chunk (+ small route chunks) | ✅ | `npm run build` output |
| 2026-12-22 | 1 | 954079a | local-windows (no Docker) | PB-01 | 99 MB working set after serving topology requests | ✅ | Includes NetworkX; indicative only |
| 2026-12-22 | 1 | 954079a | local-windows, local PostgreSQL 16 | PB-10 | topology graph p95 6.6 ms, p50 3.9 ms (40 warm requests) | ✅ | `X-Process-Time`; no network distance to the database |
| 2026-12-22 | 1 | 954079a | local build | PB-15 | 112 KB gzip main chunk; topology route 91 KB, loaded on demand | ✅ | React Flow stays out of the main chunk |
| 2026-12-22 | 2 | f3e65ea | local-windows (no Docker) | PB-01 | 113 MB working set after serving runs and telemetry | ✅ | Includes NumPy; indicative only |
| 2026-12-22 | 2 | f3e65ea | local-windows, local PostgreSQL 16 | PB-05 | 0.24 s simulate + persist, default `demo-medium` run | — | Not the free instance; measure on Render |
| 2026-12-22 | 2 | f3e65ea | local-windows, local PostgreSQL 16 | PB-10 | telemetry p95 30 ms, p50 22 ms (7 series, 40 warm requests) | ✅ | `X-Process-Time` |
| 2026-12-22 | 2 | f3e65ea | local-windows | PB-11 | 16 KB gzip for 7 series × 360 points | ✅ | |
| 2026-12-22 | 2 | f3e65ea | local PostgreSQL 16 | PB-12 | 0.16 MB row data per default `demo-medium` run (~0.2 MB with indexes) | ✅ | 99 series |
| 2026-12-22 | 2 | f3e65ea | local build | PB-15 | 113 KB gzip main chunk; charts 114 KB, loaded on demand | ✅ | |
| 2026-12-23 | 4 | d0f061d | local-windows (no Docker) | PB-02 | 216 MB peak working set after training and several detections | ✅ | Simulate and detect only; the later workflow steps do not exist yet. Indicative only |
| 2026-12-23 | 4 | d0f061d | local-windows, local PostgreSQL 16 | PB-06 | 0.27–0.30 s, default `demo-medium` run, model already trained | — | Not the free instance; measure on Render |
| 2026-12-23 | 4 | d0f061d | local-windows, local PostgreSQL 16 | PB-07 | 4.8 s training; 11.3 s for the whole first detection, including loading scikit-learn | — | A slower CPU may exceed the 15 s budget; measure on Render |
| 2026-12-23 | 4 | d0f061d | local-windows, local PostgreSQL 16 | PB-10 | detections p95 10 ms; telemetry with normal range p95 32 ms (40 warm requests each) | ✅ | `X-Process-Time` |
| 2026-12-23 | 4 | d0f061d | local PostgreSQL 16 | PB-12 | 0.16 MB row data per run; 17 detections add 8 KB | ✅ | Without indexes |
| 2026-12-23 | 4 | d0f061d | local build | PB-15 | 113 KB gzip main chunk; charts 117 KB, loaded on demand | ✅ |  |
| 2026-12-23 | 5 | f4e6eb6 | local-windows, local PostgreSQL 16 | PB-06 | 0.48–0.53 s with incident creation (3 repeats on one `demo-medium` run); 12.6 s for the first detection after a start, which trains the model | — | Not the free instance; measure on Render |
| 2026-12-23 | 5 | f4e6eb6 | local-windows, local PostgreSQL 16 | PB-10 | incident list p95 16 ms, incident detail p95 18 ms, topology graph with a run p95 18 ms (20 warm requests each) | ✅ | `X-Process-Time` |
| 2026-12-23 | 5 | f4e6eb6 | local build | PB-15 | 113 KB gzip main chunk; incident list 4 KB, incident detail 3 KB, loaded on demand | ✅ | The detail page also loads the shared topology and chart chunks |
| 2026-12-23 | 6 | 27d54d0 | local-windows, local PostgreSQL 16 | PB-08 | p50 33 ms (congestion, 4 evidence items) and 58 ms (backhaul, 12 items), max 61 ms (10 repeats each); 4.9 s for the first one after a start, which loads LangGraph | ✅ | Loading may take much longer on 0.1 CPU; measure on Render |
| 2026-12-23 | 6 | 27d54d0 | local-windows (no Docker) | PB-02 | 244 MB peak working set after simulating, detecting, and investigating | ✅ | LangGraph adds about 44 MB, only once somebody investigates. Indicative only |
| 2026-12-23 | 6 | 27d54d0 | local-windows, local PostgreSQL 16 | PB-10 | incident list max 10 ms, incident detail max 9 ms, stored investigation max 8 ms (12 warm requests each) | ✅ | `X-Process-Time` |
| 2026-12-23 | 6 | 27d54d0 | local-windows, local PostgreSQL 16 | PB-12 | about 4–8 KB per stored diagnosis | ✅ | As JSON text |
| 2026-12-23 | 6 | 27d54d0 | local build | PB-15 | 113 KB gzip main chunk; incident detail with investigation 5 KB, loaded on demand | ✅ |  |
| 2026-12-23 | 7 | 6191ea8 | local-windows, local PostgreSQL 16 | PB-09 | 11.5 s for `slice-v1` as a server job, model already trained; 19–28 s for `scripts.benchmark`, which trains it first | — | Not the free instance; measure on Render |
| 2026-12-23 | 7 | 6191ea8 | local-windows (no Docker) | PB-02 | 239 MB peak working set after simulating, detecting, investigating, evaluating, and one benchmark | ✅ | The benchmark itself adds less than 1 MB. Indicative only |
| 2026-12-23 | 7 | 6191ea8 | local-windows, local PostgreSQL 16 | PB-10 | benchmark list p95 8 ms, detail 9 ms, comparison 10 ms, stored evaluation 9 ms (20 warm requests each); evaluating once 72 ms | ✅ | `X-Process-Time` |
| 2026-12-23 | 7 | 6191ea8 | local PostgreSQL 16 | PB-13 | about 24 KB of case rows per benchmark | ✅ | At most 50 benchmarks are kept, plus baselines |
| 2026-12-23 | 7 | 6191ea8 | local build | PB-15 | 113 KB gzip main chunk; benchmark pages 2 KB and 4 KB, loaded on demand | ✅ |  |
| 2026-12-23 | 8 | c2911e6 | local-windows, local PostgreSQL 16 | PB-09 | 12.9 s for `full-v1` as a server job, model already trained; about 22 s for `scripts.benchmark --suite full-v1`, which trains it first | — | Not the free instance; measure on Render |
| 2026-12-23 | 8 | c2911e6 | local-windows, local PostgreSQL 16 | PB-06 | 0.65 s with the new drift detector and incident creation (4 default `demo-medium` runs, polled every 0.3 s); 7.8 s for the first one, which trains the model | — | Not the free instance; measure on Render |
| 2026-12-23 | 8 | c2911e6 | local-windows, local PostgreSQL 16 | PB-08 | 44–76 ms (8 investigations with ten runbooks); 1.4 s for the first one, which loads LangGraph | ✅ | AI answers not measured: no key |
| 2026-12-23 | 8 | c2911e6 | local-windows (no Docker) | PB-02 | 239 MB peak working set after simulating, detecting, investigating, and one `full-v1` benchmark | ✅ | Without AI requests. Indicative only |
| 2026-12-23 | 8 | c2911e6 | local build | PB-15 | 113 KB gzip main chunk | ✅ |  |
| 2026-12-23 | 9 | a206963 | local-windows, local PostgreSQL 16 | PB-10 | dashboard p95 23 ms, incident report p95 33 ms, benchmark report p95 13 ms (40 warm requests each) | ✅ | `X-Process-Time`; the first report after a start took 141 ms, which loads Jinja2 |
| 2026-12-23 | 9 | a206963 | local-windows (no Docker) | PB-01 | 121 MB working set after serving the dashboard and reports (115 MB before) | ✅ | Without simulations or detection. Indicative only |
| 2026-12-23 | 9 | a206963 | local build | PB-15 | 115 KB gzip main chunk | ✅ |  |
| 2026-12-23 | 9 | a206963 | local production build, headless Chrome 1280 × 900 | PB-16 | dashboard 220–284 ms, incident detail 352–364 ms (5 loads each, empty cache) | ✅ | No network distance; measure again on Vercel |
| 2026-12-25 | 10 | c41aa55+ | local-windows (no Docker) | PB-02 | 243 MB peak working set: `scripts.resource_check`, a fresh process through simulate, detect, investigate, evaluate, incident report, `slice-v1` benchmark, its report, dashboard | ✅ | Now a test (`test_resources.py`); CI measures RSS on Linux. Indicative only |
| 2026-12-25 | 10 | c41aa55+ | local PostgreSQL 16 | PB-12 | 155 KB telemetry per default `demo-medium` run (`pg_column_size`) | ✅ | Same check in `test_resources.py` |
| 2026-12-25 | 10 | c41aa55+ | local PostgreSQL 16 | PB-13 | 42 MB database with 200 runs, the `MAX_VISITOR_RUNS` cap (telemetry 34 MB with indexes) | ✅ | Runs copied in SQL, not simulated |
| 2026-12-25 | 10 | c41aa55+ | local-windows, local PostgreSQL 16, 200 runs | PB-10 | client time p50 / max of 10 warm requests: dashboard 49 / 52 ms, runs list 19 / 22 ms (last page too), incidents 22 / 26 ms, incident 21 / 23 ms, telemetry of one component 40 / 44 ms, incident report 75 / 78 ms | ✅ | Telemetry uses the (run, component, metric) index: 0.3 ms in the database |
| 2026-12-25 | 10 | c41aa55+ | local-windows | PB-11 | 47.5 KB telemetry response before gzip (one component, 360 points); 12.4 KB with `max_points=100` | ✅ |  |

Environment values: `local-docker-512m-0.1cpu`, `render-free`, `vercel`, `neon-free`.
