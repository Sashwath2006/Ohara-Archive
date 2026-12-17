# Ohara Archive — Development Makefile
.PHONY: help dev dev-api dev-web dev-services stop logs \
        install install-api install-web \
        test test-api lint lint-api format \
        health clean

# ─── Colours ──────────────────────────────────────────────────────────────
RESET  := \033[0m
BOLD   := \033[1m
TEAL   := \033[36m
RED    := \033[31m
GREEN  := \033[32m

help: ## Show this help
	@printf '$(BOLD)Ohara Archive$(RESET)\n\n'
	@printf '$(TEAL)Usage:$(RESET) make <target>\n\n'
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  $(TEAL)%-18s$(RESET) %s\n", $$1, $$2}'
	@printf '\n'

# ─── Dev ──────────────────────────────────────────────────────────────────
dev: ## Start everything (services + api + web)
	@printf '$(TEAL)Starting Ohara Archive...$(RESET)\n'
	@$(MAKE) dev-services
	@sleep 3
	@printf '$(TEAL)Starting API + Web in background...$(RESET)\n'
	@$(MAKE) -j2 dev-api dev-web

dev-services: ## Start Redis + ChromaDB + Postgres via Docker Compose
	docker compose up -d redis chromadb postgres
	@printf '$(GREEN)Services up. Redis=6379 ChromaDB=8000 Postgres=5432$(RESET)\n'

dev-api: ## Run FastAPI dev server (auto-reload)
	@printf '$(TEAL)Starting FastAPI on :8080$(RESET)\n'
	cd apps/api && uv run uvicorn ohara.main:app --host 0.0.0.0 --port 8080 --reload

dev-web: ## Run Next.js dev server
	@printf '$(TEAL)Starting Next.js on :3000$(RESET)\n'
	cd apps/web && npm run dev

stop: ## Stop all docker services
	docker compose down

logs: ## Follow docker compose logs
	docker compose logs -f

# ─── Install ──────────────────────────────────────────────────────────────
install: install-api install-web ## Install all dependencies

install-api: ## Install FastAPI deps via uv
	cd apps/api && uv sync --extra dev

install-web: ## Install Next.js deps via npm
	cd apps/web && npm install

# ─── Test ─────────────────────────────────────────────────────────────────
test: test-api ## Run all tests

test-api: ## Run FastAPI tests
	cd apps/api && uv run pytest tests/ -v

# ─── Lint / Format ────────────────────────────────────────────────────────
lint: lint-api ## Lint all

lint-api: ## Ruff lint on API
	cd apps/api && uv run ruff check src/ tests/

format: ## Auto-format API code
	cd apps/api && uv run ruff format src/ tests/

# ─── Health ───────────────────────────────────────────────────────────────
health: ## Hit the health endpoint
	@curl -sf http://localhost:8080/health | python3 -m json.tool || \
	  printf '$(RED)API not reachable — run make dev-api first$(RESET)\n'

# ─── Clean ────────────────────────────────────────────────────────────────
clean: ## Remove build artefacts and docker volumes
	docker compose down -v
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null; true
	find . -name "*.pyc" -delete 2>/dev/null; true
