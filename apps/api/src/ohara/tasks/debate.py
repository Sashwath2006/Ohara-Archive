"""Celery task: generate a Scholar's Debate for an island.

Steps:
  1. Load island name from DB
  2. Load briefing summaries + scroll data for context
  3. Call generate_debate_script (LLM)
  4. Store script in debate row; mark processing → tts
  5. Stitch TTS audio via OpenAI
  6. Save mp3 to AUDIO_DIR
  7. Mark status=complete
"""

from __future__ import annotations

import json
import os

import structlog
from celery import Task
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from ohara.core.celery import celery_app
from ohara.core.config import settings

log = structlog.get_logger(__name__)

_sync_engine = None
_SyncSession = None

AUDIO_DIR = os.environ.get(
    "AUDIO_DIR",
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "audio"),
)


def _get_session() -> Session:
    global _sync_engine, _SyncSession  # noqa: PLW0603
    if _sync_engine is None:
        _sync_url = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")
        _sync_engine = create_engine(_sync_url, pool_pre_ping=True)
        _SyncSession = sessionmaker(bind=_sync_engine)
    return _SyncSession()


def _update_debate(session: Session, debate_id: str, **fields) -> None:
    set_clauses = ", ".join(f"{k} = :{k}" for k in fields)
    session.execute(
        text(f"UPDATE debates SET {set_clauses}, updated_at = now() WHERE id = :id"),
        {**fields, "id": debate_id},
    )
    session.commit()


def _create_debate_row(session: Session, island_id: str) -> str:
    result = session.execute(
        text(
            "INSERT INTO debates (island_id, status) "
            "VALUES (:island_id, 'pending') "
            "RETURNING id"
        ),
        {"island_id": island_id},
    )
    session.commit()
    return str(result.scalar_one())


def _load_island_name(session: Session, island_id: str) -> str:
    row = session.execute(
        text("SELECT name FROM islands WHERE id = :id"),
        {"id": island_id},
    ).fetchone()
    return row[0] if row else "Unknown Island"


def _load_briefings(session: Session, island_id: str) -> list[dict]:
    rows = session.execute(
        text(
            "SELECT b.summary, b.key_topics, s.title "
            "FROM briefings b "
            "JOIN sources s ON s.id = b.source_id "
            "WHERE b.island_id = :island_id AND b.status = 'complete'"
        ),
        {"island_id": island_id},
    ).fetchall()
    result = []
    for summary, key_topics_raw, title in rows:
        try:
            key_topics = json.loads(key_topics_raw) if isinstance(key_topics_raw, str) else (key_topics_raw or [])
        except Exception:
            key_topics = []
        result.append({"title": title, "summary": summary or "", "key_topics": key_topics})
    return result


def _load_scroll(session: Session, island_id: str) -> dict | None:
    row = session.execute(
        text(
            "SELECT faqs, glossary, timeline, key_facts "
            "FROM scrolls WHERE island_id = :island_id AND status = 'complete' "
            "ORDER BY created_at DESC LIMIT 1"
        ),
        {"island_id": island_id},
    ).fetchone()
    if not row:
        return None

    def _parse(val):
        if isinstance(val, str):
            try:
                return json.loads(val)
            except Exception:
                return []
        return val or []

    return {
        "faqs": _parse(row[0]),
        "glossary": _parse(row[1]),
        "timeline": _parse(row[2]),
        "key_facts": _parse(row[3]),
    }


@celery_app.task(
    name="ohara.tasks.debate.generate_debate",
    bind=True,
    max_retries=1,
    default_retry_delay=30,
    acks_late=True,
    queue="debate",
    soft_time_limit=480,   # 8 min — LLM + TTS audio generation
    time_limit=600,        # 10 min hard
)
def generate_debate(self: Task, island_id: str) -> dict:
    """Generate script + TTS audio for one island debate."""
    log_ctx = log.bind(island_id=island_id, task_id=self.request.id)
    log_ctx.info("debate.started")

    with _get_session() as session:
        debate_id = _create_debate_row(session, island_id)

    try:
        # ── 1. Load context ───────────────────────────────────────────────
        with _get_session() as session:
            _update_debate(session, debate_id, status="processing")
            island_name = _load_island_name(session, island_id)
            briefings = _load_briefings(session, island_id)
            scroll = _load_scroll(session, island_id)

        log_ctx.info("debate.context_loaded", briefings=len(briefings), has_scroll=scroll is not None)

        # ── 2. Generate script ────────────────────────────────────────────
        from ohara.core.debater import generate_debate_script

        script = generate_debate_script(
            island_name=island_name,
            briefings=briefings,
            scroll=scroll,
            turn_count=10,
        )

        with _get_session() as session:
            _update_debate(
                session,
                debate_id,
                script=json.dumps(script),
                status="tts",
            )

        log_ctx.info("debate.script_ready", turns=len(script))

        # ── 3. TTS + stitch ───────────────────────────────────────────────
        from ohara.core.stitcher import save_audio, stitch_audio

        mp3_bytes = stitch_audio(script)
        audio_path = save_audio(mp3_bytes, debate_id, AUDIO_DIR)

        # ── 4. Mark complete ──────────────────────────────────────────────
        with _get_session() as session:
            _update_debate(
                session,
                debate_id,
                status="complete",
                audio_path=audio_path,
            )

        log_ctx.info("debate.complete", debate_id=debate_id, audio_path=audio_path)
        return {"debate_id": debate_id}

    except Exception as exc:
        log_ctx.exception("debate.failed", error=str(exc))
        try:
            with _get_session() as session:
                _update_debate(
                    session,
                    debate_id,
                    status="error",
                    error_message=str(exc)[:1000],
                )
        except Exception:
            pass
        raise self.retry(exc=exc)
