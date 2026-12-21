# 🏴‍☠️ Ohara Archive — Deployment Guide

> Full deployment of the Ohara Archive stack on a free/near-free tier.  
> **Last updated**: Dec 21, 2026 — based on the actual production deployment.

---

## Architecture Overview

```
Browser
  │
  ▼
Vercel (Next.js 16)          → apps/web
  │  NEXT_PUBLIC_API_URL
  ▼
Railway: API Service         → apps/api  (FastAPI + Uvicorn, port $PORT)
  │  DATABASE_URL            → Neon (Postgres, asyncpg)
  │  REDIS_URL               → Upstash (Redis TLS)
  │  CHROMA_HOST             → Railway: ChromaDB Service (internal network)
  │  CLERK_SECRET_KEY        → Clerk (JWT auth)
  │  OPENAI_API_KEY          → OpenAI (chat + embeddings + TTS)
  │  TAVILY_API_KEY          → Tavily (Robin Mode web search)
  │
Railway: Worker Service      → same apps/api image, different start command
  │  (same env vars as API)
  │
Railway: ChromaDB Service    → chromadb/chroma:latest (persistent volume)
```

**Cost estimate (light usage):**

| Service | Tier | Cost |
|---|---|---|
| Vercel | Free | $0 |
| Railway API + Worker | Hobby ($5/mo credit) | ~$3–5/mo |
| Railway ChromaDB | Included in above | — |
| Neon (Postgres) | Free 0.5 GB | $0 |
| Upstash (Redis) | Free 10K cmds/day | $0 |
| Clerk (Auth) | Free 10K MAUs | $0 |

---

## Repository Layout

```
Ohara-Archive/
├── apps/
│   ├── api/                  ← FastAPI backend
│   │   ├── Dockerfile
│   │   ├── railway.toml      ← Railway API service config
│   │   ├── alembic.ini
│   │   ├── migrations/
│   │   ├── pyproject.toml
│   │   └── src/ohara/
│   └── web/                  ← Next.js frontend
├── docker-compose.yml        ← Local dev (all services)
├── DEPLOY.md                 ← This file
└── README.md
```

---

## Step 0 — Accounts you need

Sign up (free) at all of these before starting:

- [Neon](https://neon.tech) — managed Postgres
- [Upstash](https://upstash.com) — managed Redis
- [Railway](https://railway.app) — container hosting
- [Vercel](https://vercel.com) — Next.js hosting
- [Clerk](https://clerk.com) — authentication
- [OpenAI](https://platform.openai.com) — LLM + TTS
- [Tavily](https://tavily.com) — web search (Robin Mode)

---

## Step 1 — Neon (Postgres)

1. **Create project** → name it `Ohara Archive`
2. **Region**: choose closest to your Railway region (US East → `us-east-1`, Singapore → `ap-southeast-1`)
3. After creation, go to **Dashboard → Connection string**
4. Select **Direct** (not Pooler) and copy the string
5. **Modify the URL** before using it:
   - Change scheme from `postgresql://` → `postgresql+asyncpg://`
   - Add `?ssl=require` at the end (**not** `?sslmode=require` — asyncpg uses `ssl=`, not `sslmode=`)
   - **Do NOT use the `-pooler` hostname** — SQLAlchemy manages its own pool

   **Correct format:**
   ```
   postgresql+asyncpg://neondb_owner:<password>@<host>.neon.tech/neondb?ssl=require
   ```
   **Wrong formats (will fail):**
   ```
   postgresql://...                              ← wrong scheme (sync driver)
   postgresql+asyncpg://...-pooler.neon.tech/... ← pooler causes asyncpg SSL errors
   postgresql+asyncpg://...?sslmode=require      ← asyncpg doesn't accept sslmode=
   ```

6. Save this as `DATABASE_URL` for Railway

> ⚠️ **Actual deployment note**: The Neon project is in AWS AP-Southeast-1 Singapore, free plan, branch `production`. Alembic migration `0001_initial_schema` was applied successfully on first deploy.

---

## Step 2 — Upstash (Redis)

1. **Create database** → name it `ohara-redis`
2. **Region**: match your Railway region
3. TLS is enabled by default — keep it on
4. Go to **Details** tab → copy the native `rediss://` connection string (the `redis://` one is **not** TLS)

   **Correct format:**
   ```
   rediss://:<password>@<host>.upstash.io:6379
   ```

5. Save this as `REDIS_URL` for Railway

> ⚠️ **Actual deployment note**: URL uses `rediss://` (double-s). The Celery config auto-detects `rediss://` and sets `ssl_cert_reqs: None` for Upstash compatibility.

---

## Step 3 — Clerk (Auth)

1. **Create application** → choose your sign-in methods (Email + Google recommended)
2. Go to **API Keys** tab → copy:
   - `CLERK_SECRET_KEY` → `sk_test_...` (for Railway API service)
   - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` → `pk_test_...` (for Vercel frontend)
3. The app starts in **Test Mode** — switch to Production Mode when ready to go live

---

## Step 4 — Railway (3 services)

All three services live in a **single Railway project**. The API and Worker share the same Docker image; ChromaDB uses a public image.

### 4a. API Service

1. **New project** → **Deploy from GitHub repo** → connect `Sashwath2006/Ohara-Archive`
2. In the service **Settings** tab, set:
   - **Root Directory**: `apps/api`  ← **this is critical**
   - **Builder**: Dockerfile (auto-detected from `apps/api/railway.toml`)
   - **Dockerfile Path**: `Dockerfile` (relative to the root directory above)
3. The `apps/api/railway.toml` already configures the start command and health check:
   ```toml
   [build]
   builder = "dockerfile"
   dockerfilePath = "Dockerfile"

   [deploy]
   startCommand = "uv run alembic upgrade head && uv run uvicorn ohara.main:app --host 0.0.0.0 --port $PORT"
   healthcheckPath = "/health"
   healthcheckTimeout = 60
   restartPolicyType = "on_failure"
   restartPolicyMaxRetries = 3
   ```
4. Set **environment variables** (Variables tab):

   | Variable | Value | Notes |
   |---|---|---|
   | `DATABASE_URL` | `postgresql+asyncpg://...?ssl=require` | From Neon (direct, not pooler) |
   | `REDIS_URL` | `rediss://...` | From Upstash |
   | `OPENAI_API_KEY` | `sk-...` | Required in cloud mode |
   | `OPENAI_EMBED_MODEL` | `text-embedding-3-small` | Default; override if needed |
   | `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | Default; override if needed |
   | `CLERK_SECRET_KEY` | `sk_test_...` | From Clerk |
   | `OHARA_MODE` | `cloud` | `cloud` = OpenAI; `local` = Ollama |
   | `CHROMA_HOST` | *(set after step 4c)* | Internal hostname of ChromaDB service |
   | `CHROMA_PORT` | `8000` | ChromaDB default |
   | `SECRET_KEY` | *(random 32+ hex chars)* | `openssl rand -hex 32` |
   | `FRONTEND_URL` | *(set after step 5)* | Your Vercel URL |
   | `CORS_ORIGINS` | `["https://your-app.vercel.app"]` | JSON array string; no trailing slash |
   | `TAVILY_API_KEY` | `tvly-...` | Optional; needed for Robin Mode |
   | `S3_BUCKET` | `ohara-sources` | If using S3 for file storage |
   | `DEBUG` | `false` | Set `true` to enable /docs + verbose logs |

5. First deploy runs `alembic upgrade head` automatically → creates all tables in Neon
6. **Health check**: Railway probes `GET /health` → must return `200` to mark deployment healthy

> ⚠️ **Actual deployment note**: The live API URL is `ohara-archive-production.up.railway.app`. Railway project is `responsible-heart`, region `US East`.

### 4b. Worker Service (Celery)

1. Inside the **same Railway project** → **+ New** → **Empty Service**
2. Click the new service → **Settings** → connect the same GitHub repo
3. Set:
   - **Root Directory**: `apps/api`
   - **Builder**: Dockerfile
   - **Start Command** (this OVERRIDES railway.toml — paste exactly):
     ```
     uv run celery -A ohara.core.celery:celery_app worker --loglevel=info -Q default,ingest,briefing,debate,graph,research,scroll -c 2
     ```
4. Add the **same environment variables** as the API service.  
   The worker does not expose an HTTP port, so skip `FRONTEND_URL`, `CORS_ORIGINS`, `SECRET_KEY`.

   > The `-c 2` flag sets concurrency to 2 workers — suitable for Railway's starter resources.

### 4c. ChromaDB Service

1. Inside the same project → **+ New** → **Docker Image**
2. Image: `chromadb/chroma:latest`
3. Set environment variables:

   | Variable | Value |
   |---|---|
   | `IS_PERSISTENT` | `1` |
   | `ANONYMIZED_TELEMETRY` | `false` |

4. Add a **Volume**:
   - **Mount path**: `/chroma/chroma`
   - **Size**: 1 GB minimum (vectors grow fast)
5. After deploy, go to **Settings** → **Networking** → copy the **internal hostname**
   - Format: `<service-name>.railway.internal` (e.g. `chromadb.railway.internal`)
   - **This is NOT a public URL** — it only works within the Railway project network
6. Go back to **API** and **Worker** services → set:
   - `CHROMA_HOST` = the internal hostname (e.g. `chromadb.railway.internal`)
   - `CHROMA_PORT` = `8000`
7. **Redeploy** both API and Worker after setting ChromaDB env vars

> ⚠️ Volumes persist across deploys. If you delete the ChromaDB service, the volume and all vectors are gone — back up your island data first.

---

## Step 5 — Vercel (Frontend)

1. Go to [vercel.com](https://vercel.com) → **New Project** → Import from GitHub
2. Select `Sashwath2006/Ohara-Archive`
3. Set **Framework Preset**: `Next.js`
4. Set **Root Directory**: `apps/web`
5. Set **environment variables**:

   | Variable | Value |
   |---|---|
   | `NEXT_PUBLIC_API_URL` | `https://ohara-archive-production.up.railway.app` |
   | `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | `pk_test_...` from Clerk |
   | `NEXT_PUBLIC_CLERK_SIGN_IN_URL` | `/sign-in` |
   | `NEXT_PUBLIC_CLERK_SIGN_UP_URL` | `/sign-up` |
   | `NEXT_PUBLIC_CLERK_AFTER_SIGN_IN_URL` | `/upload` |
   | `NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL` | `/upload` |

6. Deploy → copy the production URL (e.g. `https://ohara-archive.vercel.app`)
7. **Back in Railway → API service → Variables**:
   - Set `FRONTEND_URL` = `https://ohara-archive.vercel.app`
   - Set `CORS_ORIGINS` = `["https://ohara-archive.vercel.app"]`
8. **Redeploy** the Railway API service

---

## Step 6 — Verify

```bash
# 1. API liveness
curl https://ohara-archive-production.up.railway.app/health
# → {"status":"ok","version":"0.1.0","mode":"cloud"}

# 2. Deep health (Postgres + Redis + ChromaDB)
curl https://ohara-archive-production.up.railway.app/health/deep
# → {"status":"ok","checks":{"postgres":{"status":"ok"},"redis":{"status":"ok"},"chromadb":{"status":"ok"}}}

# 3. Open the frontend
open https://ohara-archive.vercel.app
```

Then: sign in with Clerk → create an Island → upload a document → watch Celery ingest it.

---

## Dockerfile Notes

The `apps/api/Dockerfile` uses a **two-stage `uv sync`** to maximise Docker layer caching:

```dockerfile
# Stage 1: install deps (cached layer — only reruns when pyproject.toml changes)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Stage 2: copy source, then install the local package into the already-populated venv
COPY src/ ./src/
COPY migrations/ ./migrations/
COPY alembic.ini .
RUN uv sync --frozen --no-dev
```

> **Why**: `uv sync` with a `src/` layout (editable install) needs the source code present. Splitting into two stages means the heavy dep-install layer is only invalidated when `pyproject.toml` or `uv.lock` changes — not on every code edit.

---

## Environment Variables Reference

### API + Worker (Railway)

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | ✅ | — | `postgresql+asyncpg://...?ssl=require` |
| `REDIS_URL` | ✅ | — | `rediss://...` from Upstash |
| `OPENAI_API_KEY` | ✅ (cloud) | — | OpenAI API key |
| `CLERK_SECRET_KEY` | ✅ (cloud) | — | Clerk backend secret |
| `OHARA_MODE` | ✅ | `cloud` | `cloud` or `local` |
| `CHROMA_HOST` | ✅ | `localhost` | ChromaDB internal hostname |
| `CHROMA_PORT` | | `8000` | ChromaDB port |
| `SECRET_KEY` | ✅ | — | 32-char hex for JWT signing |
| `FRONTEND_URL` | ✅ | — | Vercel URL (for CORS) |
| `CORS_ORIGINS` | | `["http://localhost:3000"]` | JSON array of allowed origins |
| `OPENAI_EMBED_MODEL` | | `text-embedding-3-small` | Embedding model |
| `OPENAI_CHAT_MODEL` | | `gpt-4o-mini` | Chat model |
| `TAVILY_API_KEY` | | — | Web search (Robin Mode) |
| `S3_BUCKET` | | `ohara-sources` | S3 bucket for original files |
| `AWS_REGION` | | `ap-south-1` | S3 region |
| `AWS_ACCESS_KEY_ID` | | — | S3 credentials |
| `AWS_SECRET_ACCESS_KEY` | | — | S3 credentials |
| `DEBUG` | | `false` | Enables `/docs`, verbose logs |
| `ANN_TOP_K` | | `20` | Vector search candidates |
| `RERANK_TOP_K` | | `5` | Passages sent to LLM |
| `CONTEXT_TOKEN_BUDGET` | | `6000` | Max tokens per RAG context |

### Frontend (Vercel)

| Variable | Required | Description |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | ✅ | Railway API base URL |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | ✅ | Clerk publishable key |
| `NEXT_PUBLIC_CLERK_SIGN_IN_URL` | | Default: `/sign-in` |
| `NEXT_PUBLIC_CLERK_SIGN_UP_URL` | | Default: `/sign-up` |
| `NEXT_PUBLIC_CLERK_AFTER_SIGN_IN_URL` | | Default: `/upload` |
| `NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL` | | Default: `/upload` |

---

## Alembic Migrations

Migrations run **automatically** on every deploy via the start command:
```
uv run alembic upgrade head && uv run uvicorn ...
```

To create a new migration after a schema change:

```bash
# From apps/api/
uv run alembic revision --autogenerate -m "describe your change"
# Review the generated file in migrations/versions/
# Commit it — Railway will apply it on next deploy
```

To run migrations manually via Railway Shell:
```bash
# Railway dashboard → API service → Shell
uv run alembic upgrade head
uv run alembic current      # show current revision
uv run alembic history      # show all revisions
```

---

## Celery Task Queues

The worker listens on these queues:

| Queue | Tasks |
|---|---|
| `ingest` | Document parsing, chunking, embedding |
| `briefing` | Auto-summary + suggested questions |
| `debate` | Robin vs Clover podcast generation |
| `graph` | Concept graph construction |
| `research` | Robin Mode autonomous web research |
| `scroll` | Scroll/share generation |
| `default` | Everything else |

---

## Troubleshooting

| Symptom | Root Cause | Fix |
|---|---|---|
| `password authentication failed` | Wrong password in DATABASE_URL | Re-copy Neon password; don't use pooler URL |
| `SSL SYSCALL error` / asyncpg ssl error | Wrong SSL param in DATABASE_URL | Use `?ssl=require`, **not** `?sslmode=require` |
| `connection refused` to Neon | Using pooler hostname | Use direct host (no `-pooler` in hostname) |
| `AttributeError: 'PrintLogger' has no .name` | `add_logger_name` in structlog chain | Fixed in commit `34164c1` — already resolved |
| Railway build: `'src' does not exist` | `uv sync` runs before `src/` is copied | Fixed in `f828359` — Dockerfile uses two-stage sync |
| Railway build: `context canceled` at layer 2 | Wrong build context (repo root vs `apps/api`) | Fixed in `f26dc7f` — `railway.toml` added with correct paths |
| 502 `connection refused` after startup | App process died (OOM likely) | Check Railway Metrics tab for memory spikes; consider upgrading plan |
| Celery tasks stuck / not processing | Worker service not running or wrong queue names | Check Worker logs; verify `-Q` flag includes all queues |
| ChromaDB connection error | CHROMA_HOST not set or using public URL | Use internal Railway hostname (`.railway.internal`), not public domain |
| CORS errors in browser | CORS_ORIGINS doesn't match Vercel URL | Set exact URL — no trailing slash; redeploy API after Vercel deploy |
| `/health/deep` returns chromadb error | ChromaDB service not provisioned | Add ChromaDB service (Step 4c) and set CHROMA_HOST |
| Upstash SSL error in Celery | Using `redis://` instead of `rediss://` | Use `rediss://` (double-s) URL from Upstash Details tab |

---

## Commits That Fixed Deployment Issues

| Commit | Problem Fixed |
|---|---|
| `f26dc7f` | Added `apps/api/railway.toml` — fixed Railway build context (`context canceled` at layer 2) |
| `f828359` | Two-stage `uv sync` in Dockerfile — fixed `src/ does not exist` error |
| `34164c1` | Removed `add_logger_name` from structlog chain — fixed `AttributeError: PrintLogger` crash |

---

## Production Checklist

Before switching to production mode:

- [ ] Rotate Clerk from Test Mode to Production Mode
- [ ] Set `CORS_ORIGINS` to exact Vercel production URL
- [ ] Generate a strong `SECRET_KEY` (`openssl rand -hex 32`)
- [ ] Confirm Clerk sign-in redirects work end-to-end
- [ ] Set `DEBUG=false` (disables `/docs` and `/redoc`)
- [ ] Add a custom domain in Vercel (optional)
- [ ] Monitor Neon storage — free tier caps at 0.5 GB
- [ ] Monitor Upstash commands — free tier caps at 10K/day
- [ ] Add Railway Worker + ChromaDB services (steps 4b and 4c)

---

## Local Development

For local dev with all services via Docker:

```bash
# From repo root
cp apps/api/.env.example apps/api/.env
# Fill in OPENAI_API_KEY and CLERK_SECRET_KEY in apps/api/.env

docker-compose up -d          # start Postgres + Redis + ChromaDB
cd apps/api && uv run alembic upgrade head
uv run uvicorn ohara.main:app --reload --port 8080

# In a separate terminal:
uv run celery -A ohara.core.celery:celery_app worker --loglevel=info -Q default,ingest,briefing,debate,graph,research,scroll -c 2

# Frontend:
cd apps/web && npm install && npm run dev
```

API runs at `http://localhost:8080` · Frontend at `http://localhost:3000`
