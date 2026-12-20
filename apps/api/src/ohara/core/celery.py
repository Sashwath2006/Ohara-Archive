"""Celery application — connects to Redis broker."""

from __future__ import annotations

from celery import Celery

from ohara.core.config import settings

celery_app = Celery(
    "ohara",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "ohara.tasks.ingest",
        "ohara.tasks.briefing",
        "ohara.tasks.debate",
        "ohara.tasks.graph",
        "ohara.tasks.research",
        "ohara.tasks.scroll",
    ],
)

_redis_url = settings.REDIS_URL

# Upstash (and other TLS Redis providers) use rediss:// scheme.
# Celery needs explicit SSL args when the scheme is rediss://.
_use_ssl = _redis_url.startswith("rediss://")
_ssl_kwargs: dict = (
    {
        "broker_use_ssl": {"ssl_cert_reqs": None},
        "redis_backend_use_ssl": {"ssl_cert_reqs": None},
    }
    if _use_ssl
    else {}
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Route tasks to named queues
    task_routes={
        "ohara.tasks.ingest.*": {"queue": "ingest"},
        "ohara.tasks.briefing.*": {"queue": "briefing"},
        "ohara.tasks.debate.*": {"queue": "debate"},
        "ohara.tasks.graph.*": {"queue": "graph"},
        "ohara.tasks.research.*": {"queue": "research"},
        "ohara.tasks.scroll.*": {"queue": "scroll"},
    },
    # Retry on connection failure at startup (for docker-compose race)
    broker_connection_retry_on_startup=True,
    **_ssl_kwargs,
)

if __name__ == "__main__":
    celery_app.start()
