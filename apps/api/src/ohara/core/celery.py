"""Celery application — connects to Redis broker."""

from __future__ import annotations

from celery import Celery

from ohara.core.config import settings

celery_app = Celery(
    "ohara",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        # Task modules registered here as we build them
        # "ohara.tasks.ingest",
        # "ohara.tasks.briefing",
        # "ohara.tasks.debate",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Route heavy ingest tasks to a separate queue
    task_routes={
        "ohara.tasks.ingest.*": {"queue": "ingest"},
        "ohara.tasks.briefing.*": {"queue": "briefing"},
        "ohara.tasks.debate.*": {"queue": "debate"},
    },
    # Retry on connection failure at startup (for docker-compose race)
    broker_connection_retry_on_startup=True,
)

if __name__ == "__main__":
    celery_app.start()
