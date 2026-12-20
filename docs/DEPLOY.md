# 🚀 Ohara Archive — Deployment Guide (Free Tier)

This guide deploys the full stack at zero cost using:

| Layer | Service | Why |
|---|---|---|
| **Frontend** | Vercel (free) | Native Next.js, auto-deploy on push |
| **API + Worker** | Railway ($5/mo free credit) | Docker-native, runs Celery |
| **PostgreSQL** | Neon (free 0.5 GB) | Serverless Postgres, Vercel-integrated |
| **Redis** | Upstash (free 10K cmds/day) | Serverless Redis, works as Celery broker |
| **Vector DB** | ChromaDB on Railway | Same Docker container as the API service |

---

## Architecture

```
Browser
  └── Vercel  (Next.js — ohara.vercel.app)
        └── Railway  (FastAPI — api.railway.app)
              ├── Neon        (PostgreSQL)
              ├── Upstash     (Redis → Celery broker)
              └── ChromaDB    (Railway volume, same project)
       Railway  (Celery worker) ──┘
```

---

## Step 1 — Get your free accounts + API keys

Before touching any config, sign up and grab credentials from:

| Service | Sign-up URL | What you need |
|---|---|---|
| **Vercel** | https://vercel.com | (GitHub login is enough) |
| **Railway** | https://railway.app | (GitHub login; no CC needed for free tier) |
| **Neon** | https://neon.tech | Connection string (`postgresql://...`) |
| **Upstash** | https://upstash.com → Redis | `REDIS_URL` (`rediss://...`) |
| **Clerk** | https://clerk.com | Publishable key + Secret key |
| **OpenAI** | https://platform.openai.com/api-keys | API key |
| **Tavily** *(optional)* | https://tavily.com | API key (Robin Mode only) |

---

## Step 2 — Deploy the Backend on Railway

### 2a. Create a new Railway project

1. Go to https://railway.app → **New Project** → **Deploy from GitHub repo**
2. Select this repo
3. Railway will detect `railway.toml` automatically

### 2b. Set environment variables for the **API** service

In Railway dashboard → your API service → **Variables**, add:

```env
OPENAI_API_KEY=sk-...
CLERK_SECRET_KEY=sk_live_...
DATABASE_URL=postgresql+asyncpg://user:pass@ep-xxx.neon.tech/ohara?sslmode=require
REDIS_URL=rediss://default:xxx@xxx.upstash.io:6379
CHROMA_HOST=localhost
CHROMA_PORT=8000
OHARA_MODE=cloud
FRONTEND_URL=https://your-app.vercel.app
TAVILY_API_KEY=tvly-...
DEBUG=false
```

> **`FRONTEND_URL`** is the most important one — it tells the API to allow CORS from your Vercel domain.  
> Fill it in after Step 3 when you know your Vercel URL.

### 2c. Add ChromaDB as a sidecar service

1. In the same Railway project → **New Service** → **Docker Image**
2. Image: `chromadb/chroma:latest`
3. Set the internal hostname (e.g. `chromadb`) — use that as `CHROMA_HOST` in the API service
4. Add a Railway volume at `/chroma/chroma` for persistence

### 2d. Add the Celery Worker

1. **New Service** → **GitHub Repo** (same repo)
2. Override start command:
   ```
   uv run celery -A ohara.core.celery:celery_app worker --loglevel=info -Q default,ingest,briefing,debate -c 2
   ```
3. Copy the same environment variables as the API service

### 2e. Run database migrations

Once the API service is deployed and healthy:

```bash
# From your local machine (apps/api directory)
DATABASE_URL="postgresql+asyncpg://..." uv run alembic upgrade head
```

Or use Railway's one-off command runner in the dashboard.

### 2f. Note your Railway API URL

Railway gives you a public URL like `https://ohara-api-production.up.railway.app`.  
You'll need this for Step 3.

---

## Step 3 — Deploy the Frontend on Vercel

### 3a. Import the project

1. Go to https://vercel.com → **New Project** → **Import Git Repository**
2. Select this repo
3. **Root Directory**: set to `apps/web`  ← critical for a monorepo
4. Framework: Next.js (auto-detected)

### 3b. Set environment variables in Vercel dashboard

Go to **Settings → Environment Variables** and add:

```env
NEXT_PUBLIC_API_URL=https://ohara-api-production.up.railway.app
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_...
NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in
NEXT_PUBLIC_CLERK_SIGN_UP_URL=/sign-up
NEXT_PUBLIC_CLERK_AFTER_SIGN_IN_URL=/upload
NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL=/upload
```

> Set each variable for **Production**, **Preview**, and **Development** environments.

### 3c. Deploy

Click **Deploy**. First build takes ~2 minutes.

Your app is now live at `https://your-app.vercel.app`.

### 3d. Update Railway CORS

Go back to Railway → API service → Variables → update:
```
FRONTEND_URL=https://your-app.vercel.app
```

Railway redeploys automatically.

---

## Step 4 — Configure Clerk for production

In the Clerk dashboard → your app:

1. **Domains** → Add your Vercel domain: `your-app.vercel.app`
2. **Redirect URLs** → Allow:
   - `https://your-app.vercel.app/sign-in`
   - `https://your-app.vercel.app/sign-up`
   - `https://your-app.vercel.app/upload`

---

## Step 5 — Verify the deployment

```bash
# Health check
curl https://ohara-api-production.up.railway.app/health

# Should return:
# {"status":"ok","version":"0.1.0","mode":"cloud"}
```

Then open your Vercel URL, sign up, create an island, and upload a source.

---

## Free tier limits & what triggers costs

| Service | Limit | Hits when |
|---|---|---|
| Vercel | Unlimited hobby deploys | Never (hobby projects) |
| Railway | $5/mo credit | ~500 container-hours → ~20 days at min spec |
| Neon | 0.5 GB storage | ~50K document chunks stored |
| Upstash Redis | 10K commands/day | ~200 Celery tasks/day |

**Practical result**: free for experimentation and demos; pay if you ingest 100s of docs per day.

---

## Auto-deploy on push

Both Vercel and Railway watch the `main` branch by default. Push a commit → both redeploy automatically within ~2 minutes.

To deploy only when tests pass, add a GitHub Actions workflow:

```yaml
# .github/workflows/deploy.yml
name: Deploy
on:
  push:
    branches: [main]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v4
      - run: cd apps/api && uv sync --all-extras && uv run pytest tests/ -q
  # Vercel + Railway deploy automatically after this job passes
```

---

## Environment variables — full reference

### Railway API service

| Variable | Required | Example |
|---|---|---|
| `OPENAI_API_KEY` | ✅ | `sk-...` |
| `CLERK_SECRET_KEY` | ✅ | `sk_live_...` |
| `DATABASE_URL` | ✅ | `postgresql+asyncpg://user:pass@ep-xxx.neon.tech/ohara?sslmode=require` |
| `REDIS_URL` | ✅ | `rediss://default:xxx@xxx.upstash.io:6379` |
| `CHROMA_HOST` | ✅ | `chromadb` (Railway internal hostname) |
| `CHROMA_PORT` | ✅ | `8000` |
| `FRONTEND_URL` | ✅ | `https://your-app.vercel.app` |
| `OHARA_MODE` | ✅ | `cloud` |
| `TAVILY_API_KEY` | ⚠️ | `tvly-...` (Robin Mode only) |
| `DEBUG` | ➖ | `false` |

### Vercel (Next.js)

| Variable | Required | Value |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | ✅ | `https://ohara-api-production.up.railway.app` |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | ✅ | `pk_live_...` |
| `NEXT_PUBLIC_CLERK_SIGN_IN_URL` | ✅ | `/sign-in` |
| `NEXT_PUBLIC_CLERK_SIGN_UP_URL` | ✅ | `/sign-up` |
| `NEXT_PUBLIC_CLERK_AFTER_SIGN_IN_URL` | ✅ | `/upload` |
| `NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL` | ✅ | `/upload` |

---

## Troubleshooting

**CORS error in browser (`blocked by CORS policy`)**  
→ Check `FRONTEND_URL` in Railway equals your exact Vercel domain (no trailing slash)  
→ Redeploy the Railway API service after updating env vars

**`alembic upgrade head` fails (SSL error)**  
→ Neon requires SSL: add `?sslmode=require` at the end of `DATABASE_URL`  
→ For asyncpg: `postgresql+asyncpg://user:pass@host/db?ssl=require`

**Celery tasks never complete (briefing/debate stuck)**  
→ Check the worker service logs in Railway  
→ Confirm `REDIS_URL` starts with `rediss://` (Upstash requires TLS)

**Railway service crashes on startup**  
→ Check that `apps/api/Dockerfile` exists and builds locally: `docker build -f apps/api/Dockerfile .`

**Vercel build fails (`Module not found`)**  
→ Confirm Root Directory is set to `apps/web` in Vercel project settings  
→ Check all `NEXT_PUBLIC_*` env vars are set in Vercel dashboard
