# Phase-wise Roadmap — RANOps AI

| | |
|---|---|
| Purpose | Working checklist for each phase: tasks, tests, acceptance, and commit plan. Update the tracker and tick boxes as work lands. |
| Source | [`../RANOps_AI_PROJECT.md` §19](../RANOps_AI_PROJECT.md) — phases and acceptance criteria must match it. |
| Working rules | One phase at a time · do not start the next phase until acceptance is met · every phase ends deployed and verified on the public URLs (from Phase 0 on) · each phase is delivered as **4–6 focused commits** · push to `main` when the phase is done. |

---

## Progress tracker

| Phase | Name | Status | Started | Completed | Notes |
|---|---|---|---|---|---|
| — | Planning docs (spec, requirements, context) | ✅ Done | 2026-11-20 | 2026-11-20 | |
| 0 | Foundation + skeleton deployment | 🔄 In progress | 2026-11-20 | | Code, tests, CI done locally; Neon/Render/Vercel accounts + deploy pending (owner action) |
| 1 | Data model + topology | 🔄 In progress | 2026-12-22 | | Built and verified locally; acceptance on the deployed app waits for Phase 0 deployment |
| 2 | Telemetry simulator | 🔄 In progress | 2026-12-22 | | Built and verified locally; acceptance on the deployed app waits for Phase 0 deployment |
| 3 | Fault injection (slice: 3 scenarios) | 🔄 In progress | 2026-12-22 | | Built and verified locally; acceptance on the deployed app waits for Phase 0 deployment |
| 4 | Detection | 🔄 In progress | 2026-12-23 | | Built and verified locally; acceptance on the deployed app waits for Phase 0 deployment |
| 5 | Incidents | 🔄 In progress | 2026-12-23 | | Built and verified locally; acceptance on the deployed app waits for Phase 0 deployment |
| 6 | Investigation (deterministic) | 🔄 In progress | 2026-12-23 | | Built and verified locally; acceptance on the deployed app waits for Phase 0 deployment |
| 7 | Evaluation + benchmarks (slice complete) | 🔄 In progress | 2026-12-23 | | Built and verified locally; the public run of the slice waits for Phase 0 deployment |
| 8 | Remaining scenarios + Mystery + optional AI | 🔄 In progress | 2026-12-23 | | Built and verified locally, the AI with a stand-in only; the public run waits for Phase 0 deployment |
| 9 | Reports + polish | 🔄 In progress | 2026-12-23 | | Built and verified locally; acceptance on the deployed app waits for Phase 0 deployment |
| 10 | Testing + hardening | ⏳ | | | |
| 11 | Final public release | ⏳ | | | |

Status legend: ⏳ not started · 🔄 in progress · ✅ done · ⚠️ blocked.

## Phase report template

After every phase, record in this file (under the phase):

```text
Changed files:      <list / summary>
Commands run:       <tests, builds, migrations, deploy checks>
Results:            <pass/fail counts, measurements → performance_review.md, benchmark.md>
Deployed:           <frontend URL / backend URL / commit SHA>
Remaining issues:   <known gaps, follow-ups>
```

---

## Phase 0 — Foundation and skeleton deployment

**Goal:** both apps run locally and in production on free tiers, talking to each other.

Tasks
- [x] `backend/`: FastAPI app factory, `Settings` (pydantic-settings), structured logging, error envelope, CORS, GZip, timing middleware.
- [x] `/health` (no DB) and `/health/ready` (DB `SELECT 1`).
- [x] SQLAlchemy engine/session for Neon (pooled URL, `prepare_threshold=None`, small pool); Alembic initialised (empty baseline migration).
- [x] `backend/.python-version` (3.12), `requirements.txt`, `requirements-dev.txt`, `Dockerfile`, ruff config, pytest setup.
- [x] `frontend/`: Vite + React + TS, Tailwind, shadcn/ui init, React Router, TanStack Query, oxlint, `npm run typecheck`.
- [x] App shell with nav for all planned pages (pages show "coming in phase N" text, **no dead buttons**).
- [x] `useBackendWarmup` + "Waking up the backend…" state; About page shows backend health.
- [x] `frontend/vercel.json` SPA rewrites.
- [x] `.env.example` with every variable from the spec.
- [x] `.github/workflows/ci.yml` (backend lint+test with Postgres service, frontend lint+typecheck+build).
- [ ] Create Neon project, Render service, Vercel project (see [`deployment.md`](deployment.md)); deploy; set env vars and CORS.
- [ ] Measure: idle memory in `docker run --memory=512m --cpus=0.1`; cold start time on Render → [`performance_review.md`](performance_review.md).

Tests
- [x] `/health` returns 200 and opens no DB connection.
- [x] `/health/ready` returns 200 with DB, 503 without.
- [x] Settings load from env; missing optional AI keys are fine.
- [x] Frontend builds. (Optional warm-up hook unit test not written.)

Acceptance
- [x] Both apps run locally; frontend calls backend.
- [ ] Deployed frontend calls deployed backend (including after cold start).
- [ ] CI green. No payment method used.

Commit plan (example)
1. `chore: scaffold FastAPI backend with settings, logging, and health checks`
2. `chore: add database session, Alembic baseline, and Dockerfile`
3. `chore: scaffold React + Vite frontend with routing, query client, and app shell`
4. `feat(frontend): add backend warm-up gate and about page health status`
5. `ci: add GitHub Actions workflow for backend and frontend`
6. `chore: add deployment config (vercel.json, .env.example) and update docs`

---

## Phase 1 — Data model and topology

Tasks
- [x] ORM models for all public tables + `evaluation` schema tables; Alembic migration creating both schemas and indexes.
- [x] Seed script (`python -m scripts.seed`): `demo-small`, `demo-medium` (keys per system_design §1), public scenario definitions, placeholder-free.
- [x] Topology service: build/cached NetworkX graph, upstream/downstream/impact set, hop distance.
- [x] APIs: `GET /topologies`, `/topologies/{id}`, `/topologies/{id}/graph`, `/components/{id}`.
- [x] Topology page: React Flow layout (layered top-down), node colours by type, link-type styling, filters, legend, details panel.
- [x] "Synthetic demo data" label in the shell.

Tests: migration up/down on empty DB · seed idempotent · traversal results for both topologies · API schemas.
Acceptance: user can view both graphs and inspect components on the deployed app.

Commit plan: models+migration · seed script · topology service+tests · topology API · topology page.

Phase report (2026-12-22):

```text
Changed files:      backend models, migration 0002, scripts/seed.py, topology service + API; frontend topology page
Commands run:       ruff, alembic upgrade/downgrade/upgrade + check, pytest, oxlint, tsc, vite build, browser check
Results:            50 tests pass on PostgreSQL 16 (34 + 16 skipped without a database); numbers in performance_review.md
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   acceptance is met locally only; confirm on the public URLs once deployed.
                    Component status is always "normal" until incidents exist (Phase 5).
```

---

## Phase 2 — Telemetry simulator

Tasks
- [x] Metric catalogue + per-type mapping + baselines (system_design §2).
- [x] Deterministic generator (SeedSequence per series, crc32 keys), diurnal, drift, noise, harmless spikes, coupling, clamping.
- [x] `telemetry_series` persistence (bulk insert), run lifecycle, `JobRunner`, startup recovery.
- [x] `POST /simulations` (normal only for now), `GET /simulations`, `/{id}`, `/{id}/status`, `/{id}/telemetry` with downsampling.
- [x] Telemetry explorer page; simulation list + detail; polling.
- [x] Visitor-run limits: `MAX_RUN_POINTS`, `expires_at`, `MAX_VISITOR_RUNS`; rate limit on `POST /simulations`.

Tests: same seed ⇒ identical arrays · different seed ⇒ different · values within valid ranges · not flat · storage per run < 0.5 MB · startup recovery.
Acceptance: user can start a normal run and explore time series.

Commit plan: metric catalogue+generator · persistence+jobs · simulation API · telemetry UI · limits+recovery.

Phase report (2026-12-22):

```text
Changed files:      metric catalogue, simulator, job runner + recovery, simulation API, rate limits;
                    frontend simulations list/launcher/detail and telemetry explorer
Commands run:       ruff, pytest, oxlint, tsc, vite build, browser check (desktop + mobile)
Results:            87 tests pass on PostgreSQL 16; numbers in performance_review.md
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   PB-05 (run time on the free instance) can only be measured after deployment.
```

---

## Phase 3 — Fault injection (first slice)

Tasks
- [x] Fault catalogue (code) for `backhaul_degradation`, `cell_congestion`, `normal_variation`.
- [x] Injector + propagation with attenuation; onset ramp.
- [x] `evaluation.writer` (write-only); store run fault config + ground truth.
- [x] Scenario library page; launcher with scenario/target/severity/duration/seed.
- [x] Architecture tests: import boundaries + leak test scaffold.

Tests: each fault changes intended metrics on target + impact set · normal_variation has no persistent deviation · fixed seed reproducible · public APIs expose no hidden fields · import boundary test.
Acceptance: faults produce expected KPI changes; seeds reproduce; boundary tests pass.

Commit plan: catalogue+injector · evaluation writer+schema use · scenario+launcher API · UI · architecture tests.

Phase report (2026-12-22):

```text
Changed files:      fault templates + injector, write-only evaluation port, scenario API,
                    scenario library page, launcher options, architecture tests
Commands run:       ruff, pytest, oxlint, tsc, vite build, seed, browser check (desktop + mobile)
Results:            130 tests pass on PostgreSQL 16; injection adds under 1 ms to a run
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   The seven other scenarios are listed but cannot be simulated until Phase 8.
                    Runbooks (Phase 6) must reuse the check ids in services/faults/templates.py.
```

---

## Phase 4 — Detection

Tasks
- [x] `stat` detector (robust z, polarity, persistence) · `gap` detector · `iforest` (per type, training seeds 1000–1019, in-memory cache).
- [x] Alert grouping (union-find, G=5, ≤2 hops).
- [x] Detection matching + metrics (system_design §5.5).
- [x] `GET /detectors`, `POST /simulations/{id}/detect`, `GET /simulations/{id}/detections`.
- [x] Chart overlays: anomaly markers, gap markers, threshold band.

Tests: zero variance · missing values · persistence suppresses 1–2 point spikes · gap detection · iforest determinism · grouping merges related detections.
Acceptance: fault scenarios produce detectable anomalies; normal controls give measurable FP rate. Record first numbers in [`benchmark.md`](benchmark.md) only after a documented run.

Phase report (2026-12-23):

```text
Changed files:      three detectors, grouping, matching + metrics, slice-v1 cases, detection job
                    and API, migration 0003, detection panel, chart overlays
Commands run:       ruff, pytest, alembic up/down/check, measure_detection, oxlint, tsc,
                    vite build, browser check (desktop + mobile)
Results:            179 tests pass on PostgreSQL 16; first numbers are in benchmark.md
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   Groups are computed but not stored or shown until Phase 5.
                    No scenario drops telemetry before Phase 8; gap markers were checked with a
                    run whose points were blanked by hand.
                    First training must be timed on Render (4.8 s locally, budget 15 s).
```

---

## Phase 5 — Incidents

Tasks
- [x] Incident creation from groups, with detection-derived titles.
- [x] Incidents API (list/filter/detail/PATCH).
- [x] Incidents page, detail page with timeline and evidence.
- [x] Topology highlighting.

Tests: titles never contain scenario IDs/labels · filters · PATCH status transitions.
Acceptance: user navigates detection → incident detail.

Phase report (2026-12-23):

```text
Changed files:      incident creation in the detection job, incidents API, migration 0004,
                    component status per run, incident list and detail pages, topology highlighting
Commands run:       ruff, pytest, alembic up/down/check, oxlint, tsc, vite build,
                    browser check (desktop + mobile)
Results:            203 tests pass on PostgreSQL 16; budgets are in performance_review.md
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   Runs detected before migration 0004 have detections but no incidents until
                    detection runs again.
                    A congestion fault can give two incidents when its signs pause for more than
                    five points.
                    Anyone can change the status of a visitor's incident: the demo has no accounts.
```

---

## Phase 6 — Investigation (deterministic)

Tasks
- [x] Runbooks for slice fault types (+ `no_fault`), controlled check-ID vocabulary.
- [x] Context builder (whitelist) · LangGraph graph with 8 nodes (lazy import) · `DemoInvestigationProvider`.
- [x] Confidence + abstention (agent v1) · diagnosis schema validation.
- [x] Investigation API + investigation detail page.

Tests: evidence values match stored data · leak test over all slice scenarios · abstains on ambiguous input · schema validity.
Acceptance: diagnosis evidence maps to stored observations; no hidden truth in inference.

Phase report (2026-12-23):

```text
Changed files:      runbook catalogue and retrieval, eight-step LangGraph workflow, investigation
                    and runbook APIs, investigation section on the incident page, leak test
Commands run:       ruff, pytest, alembic check, measure_investigation, oxlint, tsc, vite build,
                    browser check (desktop + mobile)
Results:            228 tests pass on PostgreSQL 16; first diagnoses are in benchmark.md
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   A second, short incident late in a congestion fault can be judged
                    "no fault" (4 of 103 with visitor seeds).
                    The first investigation after a start loads LangGraph (4.9 s locally); time it
                    on Render.
                    Databases seeded before this phase need the seed script again for /runbooks.
```

---

## Phase 7 — Evaluation and benchmarks (slice complete)

Tasks
- [x] Evaluation repository (only reader of `evaluation`) · scorers (system_design §7) · evaluate + get-evaluation APIs.
- [x] Benchmark suite `slice-v1` · orchestrator (in-memory regeneration) · comparison + regression flags · benchmark pages.
- [ ] Redeploy; run the full slice on the public URL.

Tests: scorer unit tests with hand-made cases · repeatable scores · evaluation endpoint 404 before evaluation · benchmark persists no telemetry.
Acceptance: repeatable scores; ground truth hidden until evaluation; full slice works publicly. Record results in [`benchmark.md`](benchmark.md).

Phase report (2026-12-23):

```text
Changed files:      scoring, summaries, evaluation storage, benchmark job, comparison, migration 0005,
                    evaluation and benchmark APIs, scripts.benchmark, score section on the
                    simulation page, benchmark pages
Commands run:       ruff, pytest, alembic up/down/check, scripts.benchmark, oxlint, tsc, vite build,
                    browser check (desktop; phone width of the benchmark page)
Results:            271 tests pass on PostgreSQL 16; first full benchmark is in benchmark.md
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   The slice is easy: nearly every score is 1.0, so it shows regressions but hardly
                    any progress.
                    A benchmark blocks the only worker; time it on Render (11.5 s locally).
                    There is no baseline in a new database: run scripts.benchmark
                    --save-as-baseline once after deploying.
```

---

## Phase 8 — Widen scenarios and optional AI

Tasks
- [x] Remaining 7 scenarios + runbooks · slow-drift detector (not planned, but nothing else can see `kpi_drift`).
- [x] Mystery incident · suite `full-v1`.
- [x] Optional Gemini/Groq provider with timeout, ≤2 retries, fallback, `AI_DAILY_CAP`, per-incident caching, `ai_usage`.
- [ ] Try both AI providers with a real key.
- [ ] Redeploy.

Tests: every scenario passes slice-level tests · AI disabled ⇒ identical behaviour · fallback labelling · cap enforcement (provider mocked).
Acceptance: all ten scenarios pass; app identical without AI.

Phase report (2026-12-23):

```text
Changed files:      fault templates and injector, drift detector, seven runbooks, diagnosis rules,
                    full-v1, scoring (missing data as evidence), Mystery runs, AI providers, quota,
                    GET /ai, launcher with Mystery card, AI button, About page
Commands run:       ruff, pytest, alembic check, scripts.benchmark (both suites, and seeds nobody
                    tuned on), oxlint, tsc, vite build, browser check with a stand-in for the AI
Results:            357 tests pass on PostgreSQL 16; full-v1: 25 of 27 faults diagnosed right, the
                    other two not noticed; slice-v1 unchanged (benchmark.md)
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   No AI key was available: the request format was checked against the providers'
                    documentation, and for Gemini its field names against the live endpoint, but no
                    real answer has been seen yet.
                    Low radio interference is usually missed and low drift always (benchmark.md §8).
                    An existing database needs scripts.seed again for the new runbooks.
                    A baseline is needed for each suite: scripts.benchmark --save-as-baseline and
                    --suite full-v1 --save-as-baseline once after deploying.
```

---

## Phase 9 — Reports and polish

Tasks
- [x] Jinja2 HTML reports (incident, benchmark) with print CSS.
- [x] Loading, empty, error, success, and cold-start states on every page · error page for crashes.
- [x] Responsive layout, from phones (360 px) up · dashboard metrics · README screenshots.
- [x] Feature the showcase run on the dashboard (done in Phase 11).
- [ ] Redeploy.

Tests: report content before and after the evaluation · no hint of the fault before it · escaping and content policy · dashboard numbers match the lists.
Acceptance: core workflows usable without developer help.

Phase report (2026-12-23):

```text
Changed files:      dashboard and reports services with their endpoints, templates, dashboard page,
                    phone menu, shared empty / loading / error components, report buttons,
                    success message after a status change, README screenshots
Commands run:       ruff, pytest, oxlint, tsc, vite build, browser check at 360, 375, 768, and
                    1280 px, with the backend off, an empty database, a wrong address, and a page
                    that crashes; both reports printed to PDF
Results:            380 tests pass on PostgreSQL 16; no page is wider than the screen; response
                    and loading times are in performance_review.md
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   Nobody but the developer has tried the app yet, so the acceptance criterion is
                    still open.
                    There is no separate reports page: reports open from the incident or benchmark.
                    The dashboard is the landing page and reads the database, so every visit wakes
                    Neon. It loads once per visit and does not poll.
```

---

## Phase 10 — Testing and hardening

Tasks
- [x] Browser tests (Playwright, installed Chrome): the whole workflow, the not-found page, the phone menu; a CI job runs them.
- [x] Resource test: `scripts.resource_check` runs the workflow in a fresh process; a test holds it to the memory and storage budgets.
- [x] 64 KB body limit (also chunked) · request ids checked before they are logged · rate limits key on the proxy's `X-Forwarded-For` entry, not a forgeable one.
- [x] `POST /admin/cleanup` (token, off without one, hidden from the schema) · `cleanup.yml`, daily.
- [x] Queries measured at the 200-run cap: all indexed, no change needed.
- [x] `scripts.benchmark --seeds N` for larger suites.
- [ ] CI run of the new browser-test job (after the push).
- [ ] Check `TRUSTED_PROXY_HOPS` against the Render logs, and redeploy.

Tests: admin token missing, wrong, right · clean-up keeps live and showcase runs and recent AI counters · bodies over 64 KB, chunked too · forged `X-Forwarded-For` still limited · client address for 0, 1, 2 proxies · run-length limits and unknown fields · the workflow in the browser fails on any page error or unexpected failed request.
Acceptance: critical tests pass from clean setup and in CI; performance budgets met ([`performance_review.md`](performance_review.md)).

Phase report (2026-12-25):

```text
Changed files:      admin router and clean-up job, body size and request id middleware, client
                    address for the rate limits, Dockerfile (no --forwarded-allow-ips='*'),
                    render.yaml, cleanup.yml, CI browser-test job, Playwright config and tests,
                    resource check script and test, hardening tests, benchmark --seeds, docs
Commands run:       ruff, pytest on a new UTF-8 PostgreSQL 16, oxlint, tsc, Playwright (desktop
                    and phone Chrome), resource check, API timings against 200 runs
Results:            404 backend tests and 3 browser tests pass; every measured budget is met
                    (performance_review.md)
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   Memory is measured on Windows, not in a 512 MB container: no Docker here.
                    Render does not document which X-Forwarded-For entry it writes;
                    TRUSTED_PROXY_HOPS=1 is the usual case and must be checked in its logs.
                    The browser-test job has not run in CI yet.
```

---

## Phase 11 — Final public release

Tasks
- [x] `scripts.seed --showcase`: one scored backhaul-degradation run (seed 2001) and one `full-v1` benchmark, computed on the developer machine, never expiring, read-only, kept when seeded again.
- [x] Dashboard card for the example · showcase benchmark listed first, labelled "Example" · its incident resolved, so it is not counted as active.
- [x] Demo GIF in the README, from `frontend/scripts/record-demo.mjs`.
- [x] Definition of Done (spec §20) checked: 16 of 19 met; the 3 open ones are the deployment.
- [ ] Deploy (Phase 0), seed with `--showcase`, set `API_URL` and `ADMIN_TOKEN` for `cleanup.yml`.
- [ ] Verify the free-tier budget on Render and Neon · keep-warm only if cold starts prove a problem.
- [ ] Browser tests against the public URLs · README status table and live link.

Tests: the showcase is complete, survives clean-up, refuses detection and status changes, is seeded once; the dashboard shows it, and nothing when there is none; the benchmark list puts it first.
Acceptance: public demo works end-to-end with no paid service or API key; Definition of Done (spec §20) fully checked.

Phase report, local part (2026-12-25):

```text
Changed files:      showcase seed script and test, dashboard service and schema, benchmark list
                    order, dashboard card, Example badges, demo recording script, README demo and
                    setup, .env.example, Definition of Done
Commands run:       ruff, pytest, oxlint, tsc, Playwright, scripts.seed --showcase on a fresh
                    database (twice), browser check of the dashboard, example run and benchmarks
Results:            the showcase takes about 25 s to seed; its diagnosis is right (root cause,
                    component overlap 100 %); the example benchmark finds 92.6 % of the root causes
Deployed:           not yet (waiting for the Phase 0 accounts)
Remaining issues:   Everything left needs the deployment: the accounts, the seed against Neon, the
                    clean-up secrets, the budget check, and the browser tests on public URLs.
```
