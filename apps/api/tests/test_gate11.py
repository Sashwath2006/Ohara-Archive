"""Gate 11: deployment config tests.

Validates that all deployment artefacts are present and well-formed:
  - Dockerfile copies uv.lock and runs alembic before uvicorn
  - railway.toml has the right sections and migration in startCommand
  - vercel.json has NEXT_PUBLIC_API_URL
  - Celery task includes are uncommented and all queues are routed
  - Upstash SSL branch is present in celery.py
  - Initial Alembic migration file exists and is syntactically valid
  - DEPLOY.md exists with the key service sections
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent  # apps/api
REPO_ROOT = ROOT.parent.parent       # project root


# ── helpers ────────────────────────────────────────────────────────────────

def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ── Dockerfile ─────────────────────────────────────────────────────────────

def test_dockerfile_copies_uv_lock():
    """uv.lock must be copied alongside pyproject.toml before uv sync."""
    dockerfile = _read(ROOT / "Dockerfile")
    assert "uv.lock" in dockerfile, "Dockerfile must COPY uv.lock"


def test_dockerfile_uses_frozen_sync():
    """uv sync must use --frozen to guarantee reproducible installs."""
    dockerfile = _read(ROOT / "Dockerfile")
    assert "--frozen" in dockerfile, "Dockerfile must pass --frozen to uv sync"


def test_dockerfile_runs_migrations():
    """CMD must run alembic upgrade head before uvicorn."""
    dockerfile = _read(ROOT / "Dockerfile")
    assert "alembic upgrade head" in dockerfile, \
        "Dockerfile CMD must run alembic upgrade head"


def test_dockerfile_copies_migrations_dir():
    """Migrations directory must be copied into the image."""
    dockerfile = _read(ROOT / "Dockerfile")
    assert "COPY migrations/" in dockerfile, \
        "Dockerfile must COPY the migrations/ directory"


# ── railway.toml ───────────────────────────────────────────────────────────

def test_railway_toml_start_command_has_migration():
    """railway.toml startCommand must include alembic upgrade head."""
    toml_text = _read(REPO_ROOT / "railway.toml")
    assert "alembic upgrade head" in toml_text, \
        "railway.toml startCommand must include alembic upgrade head"


def test_railway_toml_documents_worker_queues():
    """railway.toml must document all 7 Celery queues for the worker service."""
    toml_text = _read(REPO_ROOT / "railway.toml")
    for queue in ("ingest", "briefing", "debate", "graph", "research", "scroll"):
        assert queue in toml_text, \
            f"railway.toml worker startCommand must include queue '{queue}'"


def test_railway_toml_documents_chromadb_service():
    """railway.toml must document the ChromaDB Railway service setup."""
    toml_text = _read(REPO_ROOT / "railway.toml")
    assert "chromadb" in toml_text.lower(), \
        "railway.toml must document the ChromaDB Railway service"
    assert "IS_PERSISTENT" in toml_text, \
        "railway.toml must mention IS_PERSISTENT env var for ChromaDB"


# ── vercel.json ────────────────────────────────────────────────────────────

def test_vercel_json_has_api_url():
    """vercel.json must define NEXT_PUBLIC_API_URL in env."""
    import json
    vercel = json.loads(_read(REPO_ROOT / "apps/web/vercel.json"))
    assert "NEXT_PUBLIC_API_URL" in vercel.get("env", {}), \
        "vercel.json must have NEXT_PUBLIC_API_URL in env"


# ── celery.py ──────────────────────────────────────────────────────────────

def test_celery_task_includes_all_modules():
    """All 6 task modules must be in the Celery include list."""
    celery_path = ROOT / "src/ohara/core/celery.py"
    source = _read(celery_path)
    for module in (
        "ohara.tasks.ingest",
        "ohara.tasks.briefing",
        "ohara.tasks.debate",
        "ohara.tasks.graph",
        "ohara.tasks.research",
        "ohara.tasks.scroll",
    ):
        assert module in source, \
            f"celery.py must include task module '{module}'"


def test_celery_upstash_ssl_handling():
    """celery.py must detect rediss:// and configure SSL for Upstash."""
    celery_path = ROOT / "src/ohara/core/celery.py"
    source = _read(celery_path)
    assert "rediss://" in source, \
        "celery.py must handle the rediss:// scheme for Upstash TLS"
    assert "broker_use_ssl" in source, \
        "celery.py must set broker_use_ssl when using rediss://"


def test_celery_all_queues_routed():
    """All 6 task namespaces must have explicit queue routing."""
    celery_path = ROOT / "src/ohara/core/celery.py"
    source = _read(celery_path)
    for queue in ("ingest", "briefing", "debate", "graph", "research", "scroll"):
        assert f'"queue": "{queue}"' in source, \
            f"celery.py task_routes must include queue '{queue}'"


# ── Alembic initial migration ──────────────────────────────────────────────

def test_initial_migration_file_exists():
    """The initial Alembic migration file must exist in migrations/versions/."""
    versions_dir = ROOT / "migrations/versions"
    migration_files = list(versions_dir.glob("*initial*.py"))
    assert migration_files, \
        "No initial schema migration found in migrations/versions/"


def test_initial_migration_is_valid_python():
    """The initial migration must be valid Python (ast.parse)."""
    versions_dir = ROOT / "migrations/versions"
    migration_files = list(versions_dir.glob("*initial*.py"))
    for f in migration_files:
        try:
            ast.parse(f.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            raise AssertionError(f"Migration {f.name} has a syntax error: {exc}") from exc


def test_initial_migration_has_all_tables():
    """Initial migration must create all 10 core tables."""
    versions_dir = ROOT / "migrations/versions"
    migration_files = list(versions_dir.glob("*initial*.py"))
    assert migration_files, "No initial migration found"
    source = migration_files[0].read_text(encoding="utf-8")
    for table in (
        "islands", "sources", "conversations", "messages",
        "briefings", "scrolls", "debates",
        "knowledge_graphs", "robin_research", "island_shares",
    ):
        assert table in source, \
            f"Initial migration must create table '{table}'"


def test_initial_migration_down_revision_is_none():
    """down_revision must be None — this is the first (root) migration."""
    versions_dir = ROOT / "migrations/versions"
    migration_files = list(versions_dir.glob("*initial*.py"))
    assert migration_files, "No initial migration found"
    source = migration_files[0].read_text(encoding="utf-8")
    assert re.search(r"down_revision.*=\s*None", source), \
        "Initial migration down_revision must be None"


# ── DEPLOY.md ──────────────────────────────────────────────────────────────

def test_deploy_md_exists():
    """DEPLOY.md must exist in the repo root."""
    assert (REPO_ROOT / "DEPLOY.md").exists(), \
        "DEPLOY.md not found — deployment guide is missing"


def test_deploy_md_covers_all_services():
    """DEPLOY.md must document all 4 external services."""
    deploy = _read(REPO_ROOT / "DEPLOY.md")
    for service in ("Neon", "Upstash", "Railway", "Vercel"):
        assert service in deploy, \
            f"DEPLOY.md must have a section for {service}"


def test_deploy_md_has_troubleshooting():
    """DEPLOY.md must include a Troubleshooting section."""
    deploy = _read(REPO_ROOT / "DEPLOY.md")
    assert "Troubleshooting" in deploy, \
        "DEPLOY.md must include a Troubleshooting section"
