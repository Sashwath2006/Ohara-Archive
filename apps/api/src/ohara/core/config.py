"""Centralised settings — loaded from .env at startup."""

from __future__ import annotations

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────
    APP_NAME: str = "Ohara Archive API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    # ── CORS ─────────────────────────────────────────────────────────────
    # In production set as a JSON array string in env:
    #   CORS_ORIGINS='["https://your-app.vercel.app","http://localhost:3000"]'
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    # Optional single-URL shorthand — appended to CORS_ORIGINS at startup
    FRONTEND_URL: str = ""

    # ── Mode (cloud | local) ─────────────────────────────────────────────
    OHARA_MODE: str = "cloud"  # "cloud" → OpenAI; "local" → Ollama

    # ── OpenAI ───────────────────────────────────────────────────────────
    OPENAI_API_KEY: str = ""
    OPENAI_EMBED_MODEL: str = "text-embedding-3-small"
    OPENAI_CHAT_MODEL: str = "gpt-4o-mini"

    # ── Ollama (local mode) ───────────────────────────────────────────────
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_EMBED_MODEL: str = "mxbai-embed-large"
    OLLAMA_CHAT_MODEL: str = "llama3.1:8b"

    # ── Redis ─────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── ChromaDB ──────────────────────────────────────────────────────────
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8000

    # ── Postgres ──────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://ohara:ohara@localhost:5432/ohara"

    # ── Storage ───────────────────────────────────────────────────────────
    S3_BUCKET: str = "ohara-sources"
    AWS_REGION: str = "ap-south-1"

    # ── Auth (Clerk) ──────────────────────────────────────────────────────
    CLERK_SECRET_KEY: str = ""

    # ── Tavily (Robin Mode) ───────────────────────────────────────────────
    TAVILY_API_KEY: str = ""

    # ── Retrieval ─────────────────────────────────────────────────────────
    ANN_TOP_K: int = 20
    RERANK_TOP_K: int = 5
    CONTEXT_TOKEN_BUDGET: int = 6000
    EMBED_CACHE_TTL: int = 604800  # 7 days

    @field_validator("OHARA_MODE")
    @classmethod
    def validate_mode(cls, v: str) -> str:
        if v not in {"cloud", "local"}:
            raise ValueError("OHARA_MODE must be 'cloud' or 'local'")
        return v

    @field_validator("CLERK_SECRET_KEY")
    @classmethod
    def validate_clerk_key(cls, v: str, info) -> str:
        # Only required in cloud mode — local dev can omit it.
        mode = (info.data or {}).get("OHARA_MODE", "cloud")
        if mode == "cloud" and not v:
            raise ValueError(
                "CLERK_SECRET_KEY is required when OHARA_MODE=cloud. "
                "Set it in your .env or Railway environment."
            )
        return v

    @field_validator("OPENAI_API_KEY")
    @classmethod
    def validate_openai_key(cls, v: str, info) -> str:
        # Only required in cloud mode — checked after OHARA_MODE is validated.
        # Pydantic v2 validators receive a ValidationInfo object via `info`.
        mode = (info.data or {}).get("OHARA_MODE", "cloud")
        if mode == "cloud" and not v:
            raise ValueError(
                "OPENAI_API_KEY is required when OHARA_MODE=cloud. "
                "Set it in your .env or Railway environment."
            )
        return v


# Module-level singleton — import this everywhere
settings = Settings()
