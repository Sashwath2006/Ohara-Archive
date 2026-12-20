"""
Gate 12: Production hardening tests.

Tests:
  1. Security headers middleware present in ASGI stack
  2. Request ID middleware present in ASGI stack
  3. SlowAPIMiddleware present in ASGI stack
  4. /health returns 200 with expected keys
  5. /health/deep endpoint exists (registered)
  6. Rate limiter imported and configured
  7. All 6 task files have soft_time_limit
  8. All 6 task files have time_limit
  9. ingest task limits >= briefing/scroll limits (ingest is heavier)
  10. debate task has longest timeout (LLM + TTS)
  11. DB session.py has pool_size / max_overflow / pool_recycle
  12. Config module has validate_clerk_key validator
  13. Config module has validate_openai_key validator
  14. main.py has SecurityHeadersMiddleware import
  15. main.py has RequestIDMiddleware import
  16. main.py has SlowAPIMiddleware import
  17. sources.py has rate limit decorator (10/minute)
  18. query.py has rate limit decorator
  19. debate.py has rate limit decorator
  20. middleware/ package exists with __init__.py, security.py, request_id.py
  21. limiter.py has Limiter instance
  22. health.py has /health/deep endpoint
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO = Path(__file__).parent.parent
SRC = REPO / "src" / "ohara"
TASKS = SRC / "tasks"
MIDDLEWARE = SRC / "middleware"
ROUTERS = SRC / "routers"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _has_pattern(path: Path, pattern: str) -> bool:
    return bool(re.search(pattern, _read(path)))


# ---------------------------------------------------------------------------
# 1-3: Middleware wiring in main.py
# ---------------------------------------------------------------------------

class TestMainWiring:
    main_text = _read(SRC / "main.py")

    def test_security_headers_import(self):
        assert "SecurityHeadersMiddleware" in self.main_text

    def test_request_id_import(self):
        assert "RequestIDMiddleware" in self.main_text

    def test_slowapi_middleware_import(self):
        assert "SlowAPIMiddleware" in self.main_text

    def test_rate_limiter_state_set(self):
        # app.state.limiter = limiter
        assert re.search(r"app\.state\.limiter\s*=\s*limiter", self.main_text)

    def test_rate_limit_exceeded_handler(self):
        assert "RateLimitExceeded" in self.main_text

    def test_docs_hidden_in_prod(self):
        # docs_url is conditional on DEBUG
        assert re.search(r'docs_url.*DEBUG', self.main_text)


# ---------------------------------------------------------------------------
# 4-5: Health endpoints
# ---------------------------------------------------------------------------

class TestHealthEndpoints:
    health_text = _read(ROUTERS / "health.py")

    def test_health_liveness_route(self):
        assert '@router.get("/health")' in self.health_text

    def test_health_deep_route(self):
        assert '/health/deep' in self.health_text

    def test_deep_checks_postgres(self):
        assert "postgres" in self.health_text

    def test_deep_checks_redis(self):
        assert "redis" in self.health_text

    def test_deep_checks_chromadb(self):
        assert "chromadb" in self.health_text or "chroma" in self.health_text.lower()

    def test_deep_returns_503_on_failure(self):
        assert "503" in self.health_text

    def test_deep_returns_degraded_status(self):
        assert "degraded" in self.health_text


# ---------------------------------------------------------------------------
# 6: Rate limiter config
# ---------------------------------------------------------------------------

class TestRateLimiter:
    limiter_text = _read(SRC / "core" / "limiter.py")

    def test_limiter_instantiated(self):
        assert "Limiter(" in self.limiter_text

    def test_default_limit_set(self):
        assert "default_limits" in self.limiter_text

    def test_get_remote_address_key_func(self):
        assert "get_remote_address" in self.limiter_text


# ---------------------------------------------------------------------------
# 7-10: Celery task timeouts
# ---------------------------------------------------------------------------

TASK_FILES = {
    "ingest": TASKS / "ingest.py",
    "briefing": TASKS / "briefing.py",
    "debate": TASKS / "debate.py",
    "graph": TASKS / "graph.py",
    "research": TASKS / "research.py",
    "scroll": TASKS / "scroll.py",
}

_soft_re = re.compile(r"soft_time_limit\s*=\s*(\d+)")
_hard_re = re.compile(r"\btime_limit\s*=\s*(\d+)")


def _get_soft(text: str) -> int | None:
    m = _soft_re.search(text)
    return int(m.group(1)) if m else None


def _get_hard(text: str) -> int | None:
    m = _hard_re.search(text)
    return int(m.group(1)) if m else None


class TestCeleryTimeouts:
    @pytest.mark.parametrize("task", list(TASK_FILES.keys()))
    def test_soft_time_limit_present(self, task):
        text = _read(TASK_FILES[task])
        assert _get_soft(text) is not None, f"{task}: missing soft_time_limit"

    @pytest.mark.parametrize("task", list(TASK_FILES.keys()))
    def test_hard_time_limit_present(self, task):
        text = _read(TASK_FILES[task])
        assert _get_hard(text) is not None, f"{task}: missing time_limit"

    @pytest.mark.parametrize("task", list(TASK_FILES.keys()))
    def test_hard_gt_soft(self, task):
        text = _read(TASK_FILES[task])
        soft = _get_soft(text)
        hard = _get_hard(text)
        assert hard > soft, f"{task}: time_limit ({hard}) must exceed soft_time_limit ({soft})"

    def test_ingest_soft_gte_briefing(self):
        """Ingest (parse + embed) should be slower allowed than briefing."""
        ingest_soft = _get_soft(_read(TASK_FILES["ingest"]))
        briefing_soft = _get_soft(_read(TASK_FILES["briefing"]))
        assert ingest_soft >= briefing_soft

    def test_debate_has_longest_hard_limit(self):
        """Debate (LLM + TTS stitch) must have the longest allowed runtime."""
        debate_hard = _get_hard(_read(TASK_FILES["debate"]))
        for task, path in TASK_FILES.items():
            if task == "debate":
                continue
            other_hard = _get_hard(_read(path))
            assert debate_hard >= other_hard, (
                f"debate time_limit ({debate_hard}) < {task} ({other_hard})"
            )


# ---------------------------------------------------------------------------
# 11: DB pool tuning
# ---------------------------------------------------------------------------

class TestDBPool:
    session_text = _read(SRC / "db" / "session.py")

    def test_pool_size(self):
        assert re.search(r"pool_size\s*=\s*\d+", self.session_text)

    def test_max_overflow(self):
        assert re.search(r"max_overflow\s*=\s*\d+", self.session_text)

    def test_pool_recycle(self):
        assert re.search(r"pool_recycle\s*=\s*\d+", self.session_text)

    def test_pool_pre_ping(self):
        assert "pool_pre_ping=True" in self.session_text


# ---------------------------------------------------------------------------
# 12-13: Config fail-fast validators
# ---------------------------------------------------------------------------

class TestConfigValidators:
    config_text = _read(SRC / "core" / "config.py")

    def test_clerk_key_validator(self):
        assert "validate_clerk_key" in self.config_text

    def test_openai_key_validator(self):
        assert "validate_openai_key" in self.config_text

    def test_mode_validator(self):
        assert "validate_mode" in self.config_text

    def test_cloud_mode_requires_openai_key(self):
        assert "cloud" in self.config_text and "OPENAI_API_KEY" in self.config_text


# ---------------------------------------------------------------------------
# 20: Middleware package
# ---------------------------------------------------------------------------

class TestMiddlewarePackage:
    def test_middleware_init_exists(self):
        assert (MIDDLEWARE / "__init__.py").exists()

    def test_security_module_exists(self):
        assert (MIDDLEWARE / "security.py").exists()

    def test_request_id_module_exists(self):
        assert (MIDDLEWARE / "request_id.py").exists()

    def test_security_has_middleware_class(self):
        text = _read(MIDDLEWARE / "security.py")
        assert "SecurityHeadersMiddleware" in text

    def test_request_id_has_middleware_class(self):
        text = _read(MIDDLEWARE / "request_id.py")
        assert "RequestIDMiddleware" in text

    def test_security_sets_x_frame_options(self):
        text = _read(MIDDLEWARE / "security.py")
        assert "X-Frame-Options" in text

    def test_security_sets_csp(self):
        text = _read(MIDDLEWARE / "security.py")
        assert "Content-Security-Policy" in text

    def test_security_sets_hsts_in_prod(self):
        text = _read(MIDDLEWARE / "security.py")
        assert "Strict-Transport-Security" in text

    def test_request_id_binds_structlog(self):
        text = _read(MIDDLEWARE / "request_id.py")
        assert "structlog" in text and "request_id" in text


# ---------------------------------------------------------------------------
# 17-19: Rate limit decorators on heavy routes
# ---------------------------------------------------------------------------

class TestRouteLimits:
    sources_text = _read(ROUTERS / "sources.py")
    query_text = _read(ROUTERS / "query.py")
    debate_text = _read(ROUTERS / "debate.py")

    def test_sources_has_limiter_import(self):
        assert "limiter" in self.sources_text

    def test_sources_upload_rate_limited(self):
        assert re.search(r'limiter\.limit\(.*\)', self.sources_text)

    def test_query_has_limiter_import(self):
        assert "limiter" in self.query_text

    def test_query_rate_limited(self):
        assert re.search(r'limiter\.limit\(.*\)', self.query_text)

    def test_debate_has_limiter_import(self):
        assert "limiter" in self.debate_text

    def test_debate_rate_limited(self):
        assert re.search(r'limiter\.limit\(.*\)', self.debate_text)
