# Ohara Archive — Deployment Guide

**Stack:** Vercel (Next.js) + Railway (FastAPI + Celery + ChromaDB) + Neon (Postgres) + Upstash (Redis)  
**Estimated cost:** $0 on free tiers for light usage

---

## 1. Prerequisites

- GitHub repo pushed (this codebase)
- Accounts at: [Neon](https://neon.tech), [Upstash](https://upstash.com), [Railway](https://railway.app), [Vercel](https://vercel.com), [Clerk](https://clerk.com)

---

## 2. Neon (Postgres)

1. Create a new project → choose the region closest to you
2. Copy the **Connection string** (direct, not pooled) → format:
   ```
   postgresql+asyncpg://user:pass@host/dbname?sslmode=require
   ```
3. Keep this for `DATABASE_URL` in Railway

> **Note**: Neon provides a `postgresql://` URL — change the scheme to `postgresql+asyncpg://` for SQLAlchemy async.

---

## 3. Upstash (Redis)

1. Create a new Redis database → choose same region as Railway
2. Enable **TLS** (it's on by default)
3. Copy the **REST URL** — Celery uses the native `rediss://` URL:
   - Go to **Details** tab → copy the `rediss://` connection string
4. Keep this for `REDIS_URL` in Railway

---

## 4. Clerk (Auth)

1. Create a new application
2. Go to **API Keys** → copy:
   - `CLERK_SECRET_KEY` (for Railway API)
   - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (for Vercel frontend)
3. Under **JWT Templates** → create a template named `default` if one doesn't exist

---

## 5. Railway

You need **three services** in one Railway project.

### 5a. API Service

1. New project → **Deploy from GitHub repo**
2. Connect your repo
3. Railway should detect the `railway.toml` at the root — if not:
   - Set **Root Directory**: `/` (repo root)
   - Set **Builder**: Dockerfile
   - Set **Dockerfile Path**: `apps/api/Dockerfile`
4. Set environment variables (Variables tab):

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | `postgresql+asyncpg://...` from Neon |
   | `REDIS_URL` | `rediss://...` from Upstash |
   | `OPENAI_API_KEY` | Your OpenAI key |
   | `CLERK_SECRET_KEY` | From Clerk |
   | `CHROMA_HOST` | `chromadb.railway.internal` *(set after step 5c)* |
   | `CHROMA_PORT` | `8000` |
   | `FRONTEND_URL` | `https://your-app.vercel.app` *(set after step 6)* |
   | `CORS_ORIGINS` | `https://your-app.vercel.app` |
   | `SECRET_KEY` | Any 32+ char random string |

5. First deploy will run `alembic upgrade head` automatically, creating all tables in Neon.

### 5b. Worker Service

1. Inside the same Railway project → **+ New Service** → **Empty Service**
2. Click the new service → **Settings** → connect to the same GitHub repo
3. Set:
   - **Root Directory**: `/` (repo root)  
   - **Builder**: Dockerfile  
   - **Dockerfile Path**: `apps/api/Dockerfile`
   - **Start Command** (override):
     ```
     uv run celery -A ohara.core.celery:celery_app worker --loglevel=info -Q default,ingest,briefing,debate,graph,research,scroll -c 2
     ```
4. Add the **same environment variables** as the API service (copy them).  
   The worker does NOT need `FRONTEND_URL` or `CORS_ORIGINS`.

### 5c. ChromaDB Service

1. Inside the same project → **+ New Service** → **Docker Image**
2. Image: `chromadb/chroma:latest`
3. Add environment variables:
   | Variable | Value |
   |---|---|
   | `IS_PERSISTENT` | `1` |
   | `ANONYMIZED_TELEMETRY` | `false` |
4. Add a **Volume**:
   - Mount path: `/chroma/chroma`
   - Size: at least 1 GB
5. After it deploys, go to **Settings** → copy the **internal hostname**  
   (looks like `chromadb.railway.internal`)
6. Go back to the API and Worker services → set `CHROMA_HOST` to that hostname

---

## 6. Vercel (Frontend)

1. New project → Import from GitHub
2. Set **Framework**: Next.js
3. Set **Root Directory**: `apps/web`
4. Set environment variables:

   | Variable | Value |
   |---|---|
   | `NEXT_PUBLIC_API_URL` | `https://your-api.up.railway.app` |
   | `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | From Clerk |
   | `NEXT_PUBLIC_CLERK_SIGN_IN_URL` | `/sign-in` |
   | `NEXT_PUBLIC_CLERK_SIGN_UP_URL` | `/sign-up` |
   | `NEXT_PUBLIC_CLERK_AFTER_SIGN_IN_URL` | `/upload` |
   | `NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL` | `/upload` |

5. Deploy → copy the production URL (e.g. `https://ohara-archive.vercel.app`)
6. Go back to Railway API service → update `FRONTEND_URL` and `CORS_ORIGINS` with this URL
7. Redeploy the API service

---

## 7. Verify

```bash
# Health check
curl https://your-api.up.railway.app/health

# Should return: {"status":"ok"}
```

Then open the Vercel URL in your browser — sign in with Clerk, create an island, upload a document.

---

## 8. Post-deploy: Stamp Alembic (optional)

If you later want to use `alembic revision --autogenerate` for schema changes, stamp the initial state:

```bash
# Connect to Railway API service shell (via Railway dashboard > Service > Shell)
uv run alembic stamp 0001
```

Future changes: `uv run alembic revision --autogenerate -m "describe change"` then commit the new migration file.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Connection refused` on Neon | Use `postgresql+asyncpg://` not `postgresql://` |
| Celery tasks not running | Check Worker service logs; verify `REDIS_URL` matches API |
| ChromaDB connection error | Verify `CHROMA_HOST` uses `.railway.internal` hostname, not public URL |
| CORS errors in browser | Confirm `CORS_ORIGINS` exactly matches your Vercel URL (no trailing slash) |
| `SSL SYSCALL error` on Neon | Add `?sslmode=require` to `DATABASE_URL` |
| Upstash SSL error in Celery | The `rediss://` URL is auto-detected; ensure URL starts with `rediss://` not `redis://` |
