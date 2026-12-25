# Deployment Runbook — RANOps AI (free tier only)

| | |
|---|---|
| Purpose | Step-by-step guide to deploy and operate the stack at zero cost, plus troubleshooting. |
| Source | [`../RANOps_AI_PROJECT.md` §17](../RANOps_AI_PROJECT.md) |
| Freshness | Free-tier facts checked **December 2026**. Re-check each provider's pricing/docs page before deploying and update the "Last verified" column. |

---

## 1. Free stack and limits

| Layer | Provider / plan | Key limits | Last verified |
|---|---|---|---|
| Frontend | Vercel Hobby | Free; personal, non-commercial use; 100 GB data transfer and 100 deployments a day | 2026-12 |
| Backend | Render free web service | 512 MB RAM, 0.1 CPU; 750 instance-hours/month per workspace; spins down after 15 min without inbound traffic, spin-up about one minute; ephemeral filesystem; no pre-deploy command | 2026-12 |
| Database | Neon free | 1 GB storage/project; 100 CU-hours/project/month; scales to zero after 5 min; 5 GB egress/month; writes fail when storage is full, compute stops when hours run out (no overage billing) | 2026-12 |
| CI / cron | GitHub Actions | Free for public repos; scheduled workflows are disabled after 60 days without repository activity | 2026-11 |
| LLM (optional) | Gemini free tier / Groq free tier | Small, frequently changing daily quotas; check console | 2026-11 |

### Do not use
| Option | Why |
|---|---|
| Render free Postgres | Deleted 30 days after creation |
| Supabase free | Projects pause after inactivity |
| Hugging Face Docker Spaces | Reported as paid-only for new accounts |
| Fly.io / Railway / Cloud Run / Oracle | No lasting free tier or card required |
| Vercel Python functions (backend) | Scientific Python stack likely exceeds size limits; long jobs don't fit |

Fallback backend host if Render changes terms: Koyeb free instance (verify terms first). The Dockerfile keeps migration cheap.

---

## 2. One-time setup

### 2.1 Choose a region pair
Put Render and Neon in the same geography to minimise DB latency:

| Audience | Render region | Neon region |
|---|---|---|
| India / Asia reviewers (**chosen**) | Singapore | AWS ap-southeast-1 (Singapore) |
| US reviewers | Virginia (or Ohio) | AWS us-east-1 (or us-east-2) |
| Europe reviewers | Frankfurt | AWS eu-central-1 |

### 2.2 Neon (database)
1. Sign up at neon.com (GitHub login, no card).
2. Create project `ranops-ai`, Postgres 16+, region from §2.1, database `ranops`.
3. Copy **two** connection strings from "Connect":
   - Pooled (host contains `-pooler`) → `DATABASE_URL`
   - Direct → `DIRECT_DATABASE_URL`
4. Convert both to SQLAlchemy form: `postgresql+psycopg://USER:PASSWORD@HOST/ranops?sslmode=require`.
5. Optional: create a `dev` branch for local development so production data stays clean.

### 2.3 Render (backend)
1. Sign up at render.com with GitHub (no card for free services).
2. New → Blueprint → connect `Pranjaltyagi76/RanOpsAI`. Render reads [`render.yaml`](../render.yaml): a free Docker web service `ranops-ai-api` in Singapore, root directory `backend`, health check `/health`, deployed from `main` once CI has passed.
3. Render asks for the two values the file leaves out: `DATABASE_URL` and `DIRECT_DATABASE_URL` from §2.2. It generates `ADMIN_TOKEN` itself.
4. Wait for the first deploy. The Dockerfile `CMD` runs `alembic upgrade head` and then uvicorn, because free instances have no pre-deploy command. Open `https://ranops-ai-api.onrender.com/health/ready`: it answers 200 once the database is reachable.

The Blueprint is the source of truth for plain settings: change them in `render.yaml`, not in the dashboard.

### 2.4 Vercel (frontend)
1. Sign up at vercel.com with GitHub (Hobby).
2. Add New → Project → import `Pranjaltyagi76/RanOpsAI`.
3. Settings: Root directory `frontend`, framework Vite, build `npm run build`, output `dist`, project name `ranops-ai` (gives `ranops-ai.vercel.app` if free).
4. Env var `VITE_API_BASE_URL` = Render URL (Production and Preview).
5. `frontend/vercel.json`:

   ```json
   { "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }] }
   ```

6. `render.yaml` already allows `https://ranops-ai.vercel.app`. If Vercel gives the project another address, change `CORS_ORIGINS` there and push.
7. Vite builds `VITE_API_BASE_URL` into the code, so set it before the first deploy, or redeploy after changing it.

### 2.5 Seed the database (from your machine)

After the first Render deploy has created the tables. The variable lives only in this PowerShell window, so the URL never lands in a file:

```powershell
cd backend
$env:DIRECT_DATABASE_URL = "<direct neon url>"
.venv\Scripts\alembic upgrade head        # nothing to do if Render already migrated
.venv\Scripts\python -m scripts.seed            # topologies, scenarios, runbooks
.venv\Scripts\python -m scripts.benchmark --save-as-baseline   # what later benchmarks are compared with
.venv\Scripts\python -m scripts.benchmark --suite full-v1 --save-as-baseline
.venv\Scripts\python -m scripts.seed --showcase # Phase 11: showcase run + benchmark
```

The seed script is idempotent (upserts by key/version).

---

## 3. Environment variables

```text
# ---------- Backend (Render) ----------
APP_ENV=production
DATABASE_URL=postgresql+psycopg://...-pooler.../ranops?sslmode=require
DIRECT_DATABASE_URL=postgresql+psycopg://.../ranops?sslmode=require
CORS_ORIGINS=https://ranops-ai.vercel.app
CORS_ORIGIN_REGEX=^https://ranops-ai(-[a-z0-9-]+)?\.vercel\.app$
LOG_LEVEL=INFO
DEMO_MODE=true
AI_PROVIDER=demo            # demo | gemini | groq
GEMINI_API_KEY=
GROQ_API_KEY=
AI_MODEL=                   # optional; default gemini-3.5-flash-lite or openai/gpt-oss-20b
AI_DAILY_CAP=20             # requests per UTC day, retries included; keep it below the provider's free quota
ABSTAIN_THRESHOLD=0.5
# RENDER_GIT_COMMIT is set by Render itself and recorded with every benchmark.
MAX_RUN_POINTS=720
RUN_TTL_HOURS=24
MAX_VISITOR_RUNS=200
RATE_LIMIT_DEFAULT=120/minute
TRUSTED_PROXY_HOPS=1        # proxies that append to X-Forwarded-For; the rate limits key on the entry they wrote
ADMIN_TOKEN=<long random string>

# ---------- Frontend (Vercel) ----------
VITE_API_BASE_URL=https://ranops-ai-api.onrender.com

# ---------- GitHub repository ----------
# Variables:  API_URL = https://ranops-ai-api.onrender.com
# Secrets:    ADMIN_TOKEN = <same as Render>
```

Generate `ADMIN_TOKEN` locally, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Never commit real values; keep `.env.example` in sync.

---

## 4. GitHub Actions workflows

Action versions in use: `actions/checkout@v5`, `actions/setup-python@v6`, `actions/setup-node@v5`. Bump majors deliberately, one PR at a time.

### 4.1 `ci.yml` (implemented — see [`.github/workflows/ci.yml`](../.github/workflows/ci.yml))

Runs on every push to `main` and every pull request; cancels superseded runs.

| Job | Steps |
|---|---|
| Backend | Python from `backend/.python-version` → `pip install` → `ruff check` + `ruff format --check` → Alembic `upgrade head`, `downgrade base`, `upgrade head` against a `postgres:16` service → `pytest -q` (with `DATABASE_URL` set, so the real readiness test runs) |
| Frontend | Node from `frontend/.nvmrc` → `npm ci` → `npm run lint` (oxlint) → `npm run typecheck` → `npm run build` |
| Browser tests | `postgres:16` service → backend requirements → `npm ci` → `npm run e2e`: Playwright builds the frontend, starts the backend (migrate, seed, uvicorn), and runs `frontend/e2e/` in the runner's Google Chrome, desktop and phone. A failure keeps the Playwright report for 7 days |

Tests isolate themselves from CI environment variables (`tests/conftest.py`), so `DATABASE_URL` only reaches the tests that ask for it.

### 4.2 `cleanup.yml` (implemented — see [`.github/workflows/cleanup.yml`](../.github/workflows/cleanup.yml))

Daily at 03:17 UTC, and by hand from the Actions tab: `POST {API_URL}/api/v1/admin/cleanup` with the header `X-Admin-Token`. It deletes expired visitor runs (with everything they own) and AI usage counters older than 30 days; showcase runs stay. It retries for about a minute and a half, because the first request may wake the free instance.

To turn it on after the deploy, in GitHub → Settings → Secrets and variables → Actions:
- Variables: `API_URL` = the Render address, without a trailing slash.
- Secrets: `ADMIN_TOKEN` = the value Render generated (Render → service → Environment).

Until both exist the job only prints a notice. Without `ADMIN_TOKEN` on the server the endpoint answers 503; with a wrong token, 403.

### 4.3 `keepwarm.yml` (optional)

```yaml
name: Keep backend warm
on:
  schedule: [{ cron: "*/14 * * * *" }]
  workflow_dispatch:
jobs:
  ping:
    runs-on: ubuntu-latest
    steps:
      - run: curl -fsS --max-time 90 "${{ vars.API_URL }}/health"
```

Notes:
- Pings **only** `/health` (no DB) so Neon still scales to zero.
- Uses ~744 of Render's 750 free hours → only one free Render service in the workspace.
- GitHub cron is best-effort (runs may be delayed or skipped); UptimeRobot's free 5-minute monitor is an alternative.
- Scheduled workflows stop after 60 days of no repo activity — push something or re-enable.

---

## 5. Release procedure (every phase)

1. All tests green locally and in CI.
2. Merge/push to `main` → Vercel and Render auto-deploy.
3. Render logs: migration ran, app started, no errors.
4. Smoke test (clean browser / incognito):
   - [ ] Frontend loads; warm-up state appears then clears.
   - [ ] `GET {API}/health` → 200; `GET {API}/health/ready` → 200.
   - [ ] Phase's new workflow works end-to-end.
   - [ ] No CORS errors in the console.
   - [ ] Response bodies contain no hidden fields.
   - [ ] Once, after the first deploy: Render logs show `"forwarded_hops": 1` on request lines. Render does not document its forwarding headers (checked 2026-12-25), so this is how to see that `TRUSTED_PROXY_HOPS=1` is right. With a different number, set the variable to it. The address the limits use is the entry that many places from the right of `X-Forwarded-For`; entries further left are written by the client and ignored.
5. Record URLs, commit SHA, and measurements in the phase report ([`phasewise_roadmap.md`](phasewise_roadmap.md)) and [`performance_review.md`](performance_review.md).

### Rollback
- Render: Dashboard → service → Events → previous deploy → "Rollback".
- Vercel: Deployments → previous production deployment → "Promote to Production" / Instant Rollback.
- Database: prefer forward-fix migrations; only `alembic downgrade -1` if the migration is known to be reversible and data-safe. Neon branching can snapshot before risky migrations.

---

## 6. Budget monitoring (monthly)

| Check | Where | Threshold |
|---|---|---|
| DB storage | Neon console → project → Storage | < 300 MB (alert at 500 MB) |
| DB compute | Neon console → Usage | < 60 CU-hours by mid-month |
| Render hours | Render → Billing/usage | < 750 h |
| Backend memory | Render → Metrics | peak < 400 MB |
| AI usage | `/about` page or `ai_usage` table | ≤ `AI_DAILY_CAP` |

---

## 7. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| First request takes ~1 min | Render free instance was asleep | Expected; frontend shows warm-up state; optional keep-warm |
| CORS error in browser | `CORS_ORIGINS` missing exact URL, or preview URL not matching regex | Update env var; check scheme and no trailing slash |
| Deep link (e.g. `/incidents/123`) 404 on Vercel | Missing SPA rewrite | Add `frontend/vercel.json` |
| `prepared statement "…" already exists` / does not exist | PgBouncer transaction pooling with psycopg prepared statements | `connect_args={"prepare_threshold": None}` on pooled URL |
| Alembic hangs or fails on pooled URL | Migrations need a direct session | Use `DIRECT_DATABASE_URL` in `alembic/env.py` |
| `SSL connection is required` | Missing `sslmode=require` | Add to both URLs |
| Render deploy killed / restarts with exit 137 | Out of memory | Lazy-import pandas/sklearn/LangGraph; reduce Isolation Forest training size; check `performance_review.md` |
| Runs stuck in `running` | Instance slept/restarted mid-job | Startup recovery marks them failed; re-run |
| Writes fail with storage error | Neon 1 GB reached | Run cleanup; check for telemetry stored per point or benchmark telemetry persisted by mistake |
| Neon compute hours burning while idle | Something polls the DB (health check, keep-warm, frontend polling a DB endpoint) | Ensure `/health` has no DB; stop polling when no job is running |
| AI button disabled | Daily cap reached or provider not configured | Expected; demo provider still works |
| Scheduled workflows stopped | 60 days without repo activity | Re-enable in Actions tab |
