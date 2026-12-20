"""
Top-level conftest for Ohara Archive API tests.

Sets required environment variables BEFORE any test module imports the
`ohara.core.config.Settings` singleton, so the fail-fast validators don't
raise during local pytest runs.

In production (Railway/Vercel) the real values come from the environment;
the validators correctly reject missing keys there.
"""
from __future__ import annotations

import os

# ---------------------------------------------------------------------------
# Inject stub env vars for local test runs only.
# These must be set before any `from ohara.xxx import ...` statement fires,
# because Settings() is instantiated at module import time.
# ---------------------------------------------------------------------------
_TEST_ENV: dict[str, str] = {
    "OHARA_MODE": "local",  # disables cloud-only validators
    "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
    "REDIS_URL": "redis://localhost:6379/0",
    "CHROMADB_HOST": "localhost",
    "CHROMADB_PORT": "8001",
    "CLERK_SECRET_KEY": "",   # allowed in local mode
    "OPENAI_API_KEY": "",     # allowed in local mode
    "SECRET_KEY": "test-secret-key-not-for-production",
}

for _key, _val in _TEST_ENV.items():
    os.environ.setdefault(_key, _val)
