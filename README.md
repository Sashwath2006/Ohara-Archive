# 🏛️ Ohara Archive

> *"The scholars of Ohara were not criminals. They just wanted to know the truth."*  
> — Nico Robin

**Ohara Archive** is a local-first, source-grounded document intelligence system — a NotebookLM alternative themed around the Ohara library from One Piece. Upload PDFs, websites, or YouTube videos; chat with your sources; generate audio briefings; run dual-AI debates; and explore your knowledge as a visual graph.

---

## ✨ Features

| Feature | Description |
|---|---|
| **RAG Chat** | Grounded Q&A — every answer cites the exact source passage |
| **Scholar's Briefing** | Auto-generated summary + 5 suggested questions on upload |
| **Scholars Debate** | Robin vs Clover debate your documents as a podcast episode |
| **Knowledge Web** | Visual concept graph — how ideas across your sources connect |
| **Robin Mode** | Autonomous web research — fetches and ingests sources on its own |
| **Island Sharing** | Share a read-only island via a one-time link (7-day expiry) |

---

## 🗺️ Source Types

- 📄 **PDF** — text-layer and scanned (PyMuPDF)
- 🌐 **URL / website** — Trafilatura extraction
- 🎥 **YouTube** — via transcript API
- 📝 **Plain text / Markdown**

---

## 🚀 Deployment (Free Tier)

| Layer | Service | Cost |
|---|---|---|
| Frontend | **Vercel** | Free |
| API + Celery worker | **Railway** | $5/mo free credit |
| PostgreSQL | **Neon** | Free 0.5 GB |
| Redis | **Upstash** | Free 10K cmds/day |
| ChromaDB | Railway volume | Shared with API credit |

→ See **[docs/DEPLOY.md](docs/DEPLOY.md)** for the full step-by-step guide.

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router) + Tailwind CSS + shadcn/ui |
| Backend | FastAPI (Python 3.11) · uv · structlog |
| Auth | Clerk (JWT via JWKS) |
| Vector DB | ChromaDB (cosine distance) |
| Task queue | Celery + Redis |
| Metadata DB | PostgreSQL 16 · SQLAlchemy (async) · Alembic |
| LLM | `gpt-4o-mini` (routine) / `gpt-4o` (debate, research) |
| TTS | OpenAI `tts-1` |
| Research | Tavily Search API |

---

## 📋 Prerequisites

| Tool | Version | Install |
|---|---|---|
| Docker + Docker Compose | v24+ | https://docs.docker.com/get-docker/ |
| Node.js | 20+ | https://nodejs.org |
| Python | 3.11+ | https://python.org |
| `uv` (Python package manager) | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

> **API keys you need before starting:**
> - **OpenAI** — https://platform.openai.com/api-keys
> - **Clerk** — https://clerk.com (free tier works)
> - **Tavily** *(optional — only for Robin Mode)* — https://tavily.com

---

## 🚀 Quick Start (Docker Compose — recommended)

This runs everything — Postgres, Redis, ChromaDB, the API, the Celery worker, and the Next.js frontend — in one command.

### 1. Clone & enter the project

```bash
git clone <your-repo-url> ohara-archive
cd ohara-archive
```

### 2. Create the root `.env` file

```bash
cp .env.example .env
```

Open `.env` and fill in your keys:

```env
# OpenAI
OPENAI_API_KEY=sk-...

# Clerk (from https://dashboard.clerk.com → your app → API Keys)
CLERK_SECRET_KEY=sk_live_...
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_...

# Tavily (optional — for Robin Mode autonomous research)
TAVILY_API_KEY=tvly-...

# Mode: "cloud" uses OpenAI; "local" uses Ollama (advanced)
OHARA_MODE=cloud
```

### 3. Create the frontend `.env.local`

```bash
cp apps/web/.env.local.example apps/web/.env.local
```

Fill in:

```env
NEXT_PUBLIC_API_URL=http://localhost:8080
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_...

# Clerk routing (required for sign-in/sign-up redirects)
NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in
NEXT_PUBLIC_CLERK_SIGN_UP_URL=/sign-up
NEXT_PUBLIC_CLERK_AFTER_SIGN_IN_URL=/upload
NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL=/upload
```

### 4. Build and start

```bash
docker compose up --build
```

First build takes ~3–5 minutes (downloads dependencies). Subsequent starts are fast.

### 5. Run database migrations

In a **new terminal** (while containers are running):

```bash
docker compose exec api uv run alembic upgrade head
```

### 6. Open the app

| URL | What |
|---|---|
| http://localhost:3000 | Frontend (Next.js) |
| http://localhost:8080/docs | API Swagger UI |
| http://localhost:8080/health | API health check |

---

## 🛠️ Local Development (without Docker)

Prefer faster hot-reloads and direct access to logs? Run each service manually.

### Services (still need Docker for these)

```bash
# Start only the backing services
docker compose up redis chromadb postgres -d
```

### Backend — FastAPI

```bash
cd apps/api

# Install dependencies
uv sync --all-extras

# Copy and edit the env file
cp .env.example .env
# → fill in OPENAI_API_KEY, CLERK_SECRET_KEY, DATABASE_URL, REDIS_URL, etc.

# Run migrations
uv run alembic upgrade head

# Start the API server (hot-reload)
uv run uvicorn ohara.main:app --host 0.0.0.0 --port 8080 --reload
```

### Celery Worker

```bash
cd apps/api
uv run celery -A ohara.core.celery:celery_app worker \
  --loglevel=info \
  -Q default,ingest,briefing,debate \
  -c 4
```

### Frontend — Next.js

```bash
cd apps/web

# Install dependencies
npm install

# Copy and edit the env file
cp .env.local.example .env.local
# → fill in NEXT_PUBLIC_API_URL, NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY, etc.

# Start dev server (hot-reload)
npm run dev
```

Frontend runs at http://localhost:3000, API at http://localhost:8080.

---

## 🔑 Environment Variables Reference

### `apps/api/.env`

| Variable | Required | Default | Description |
|---|---|---|---|
| `OPENAI_API_KEY` | ✅ | — | OpenAI API key |
| `CLERK_SECRET_KEY` | ✅ | — | Clerk backend secret |
| `DATABASE_URL` | ✅ | — | PostgreSQL async URL (`postgresql+asyncpg://...`) |
| `REDIS_URL` | ✅ | `redis://localhost:6379/0` | Redis broker URL |
| `CHROMA_HOST` | ✅ | `localhost` | ChromaDB host |
| `CHROMA_PORT` | ✅ | `8000` | ChromaDB port |
| `OHARA_MODE` | ✅ | `cloud` | `cloud` = OpenAI · `local` = Ollama |
| `TAVILY_API_KEY` | ⚠️ | — | Tavily key — required for Robin Mode |
| `DEBUG` | ➖ | `false` | Enable verbose structlog output |

### `apps/web/.env.local`

| Variable | Required | Description |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | ✅ | Backend base URL (e.g. `http://localhost:8080`) |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | ✅ | Clerk frontend key (`pk_live_...`) |
| `NEXT_PUBLIC_CLERK_SIGN_IN_URL` | ✅ | `/sign-in` |
| `NEXT_PUBLIC_CLERK_SIGN_UP_URL` | ✅ | `/sign-up` |
| `NEXT_PUBLIC_CLERK_AFTER_SIGN_IN_URL` | ✅ | `/upload` |
| `NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL` | ✅ | `/upload` |

---

## 🗄️ Database Migrations (Alembic)

Migrations live in `apps/api/migrations/`.

```bash
cd apps/api

# Apply all pending migrations
uv run alembic upgrade head

# Generate a new migration after changing models.py
uv run alembic revision --autogenerate -m "describe your change"

# Roll back one migration
uv run alembic downgrade -1

# Show current migration state
uv run alembic current
```

---

## 🧪 Running Tests

### Backend (pytest)

```bash
cd apps/api
uv run pytest tests/ -v
```

All 88 tests should pass. The suite uses an in-memory SQLite DB — no live services needed.

```bash
# With coverage
uv run pytest tests/ -v --tb=short

# Single gate
uv run pytest tests/test_gate7.py -v
```

### Frontend (TypeScript check)

```bash
cd apps/web
npx tsc --noEmit
```

### Linting

```bash
# Backend
cd apps/api && uv run ruff check --fix .

# Frontend
cd apps/web && npm run lint
```

---

## 📁 Project Structure

```
ohara-archive/
├── apps/
│   ├── api/                        FastAPI backend (Python 3.11)
│   │   ├── src/ohara/
│   │   │   ├── core/               Config, auth (Clerk JWKS), Celery app
│   │   │   ├── db/                 SQLAlchemy models + async session
│   │   │   ├── routers/            FastAPI routers (islands, sources, query,
│   │   │   │                       share, debate, graph, scholar, robin)
│   │   │   ├── schemas/            Pydantic v2 schemas
│   │   │   ├── services/           Ingest, embedding, RAG, TTS, research
│   │   │   └── tasks/              Celery task definitions
│   │   ├── migrations/             Alembic async migrations
│   │   ├── tests/                  Pytest test suite (88 tests, Gates 0–7)
│   │   └── pyproject.toml
│   │
│   └── web/                        Next.js 16 frontend
│       ├── src/app/
│       │   ├── (app)/              Auth-gated app shell (layout + routes)
│       │   │   ├── upload/         Island creation + source ingest
│       │   │   ├── chat/           RAG chat interface
│       │   │   ├── briefing/       Audio briefing player
│       │   │   ├── debate/         Scholars Debate audio player
│       │   │   ├── graph/          Knowledge Web (interactive graph)
│       │   │   └── robin/          Robin Mode research UI
│       │   ├── sign-in/            Clerk SignIn page
│       │   ├── sign-up/            Clerk SignUp page
│       │   ├── shared/[token]/     Public read-only island share page
│       │   └── page.tsx            Landing page
│       ├── src/components/         shadcn/ui components + custom
│       └── src/lib/                API client, utils
│
├── docs/
│   ├── PLAN.md                     Gate-by-gate implementation plan
│   ├── ARCHITECTURE.md             System design decisions
│   └── PRODUCT.md                  Product vision and user stories
│
└── docker-compose.yml              Full-stack local orchestration
```

---

## 🏴‍☠️ Terminology

| Ohara Term | Real Meaning |
|---|---|
| **Island** | A notebook — a collection of related sources |
| **Scholar** | An AI agent (summarizer, fact-checker, connector) |
| **Poneglyph** | A pinned / starred source — always retrieved first |
| **Robin Mode** | Autonomous web research via Tavily |
| **Scholars Debate** | Dual-voice AI podcast generated from your sources |
| **Buster Call** | A low-confidence answer — treat with caution |
| **The Void** | A detected knowledge gap — what your archive doesn't know |

---

## 🔧 Troubleshooting

**`alembic upgrade head` fails with connection refused**  
→ Make sure Postgres is running: `docker compose up postgres -d`

**Celery tasks hang (briefing/debate never complete)**  
→ Check the worker logs: `docker compose logs worker -f`  
→ Confirm `REDIS_URL` and `OPENAI_API_KEY` are set correctly

**Clerk sign-in redirects to a blank page**  
→ Verify all 4 `NEXT_PUBLIC_CLERK_*` URL vars are set in `apps/web/.env.local`  
→ Restart the Next.js dev server after changing `.env.local`

**ChromaDB connection refused**  
→ `docker compose up chromadb -d` — it takes ~5 seconds to become ready

**`uv sync` fails on Apple Silicon**  
→ Some packages need Rosetta: `softwareupdate --install-rosetta` then retry

---

## 📄 Licence

Apache License 2.0

---

*Built by Sashwath — B.Tech AI & Data Science, Sri Ramakrishna Engineering College. 🏴‍☠️*
