"""Celery task: Robin Mode — autonomous research for an island topic.

Pipeline:
  1. Mark RobinResearch row as processing
  2. Plan sub-questions via LLM
  3. Search each sub-question via Tavily
  4. LLM selects best URLs
  5. Create Source rows + fire ingest tasks for each URL
  6. Mark complete
"""

from __future__ import annotations

import json
import uuid

import structlog
from celery import Task
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from ohara.core.celery import celery_app
from ohara.core.config import settings

log = structlog.get_logger(__name__)

_sync_engine = None
_SyncSession = None


def _get_session() -> Session:
    global _sync_engine, _SyncSession  # noqa: PLW0603
    if _sync_engine is None:
        _sync_url = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")
        _sync_engine = create_engine(_sync_url, pool_pre_ping=True)
        _SyncSession = sessionmaker(bind=_sync_engine)
    return _SyncSession()


def _append_event(session: Session, robin_id: str, event: dict) -> None:
    """Append a progress event to the robin_research.events JSON column."""
    row = session.execute(
        text("SELECT events FROM robin_research WHERE id = :id"),
        {"id": robin_id},
    ).mappings().first()
    if not row:
        return
    events = row["events"] or []
    if isinstance(events, str):
        events = json.loads(events)
    events.append(event)
    session.execute(
        text("UPDATE robin_research SET events=:ev, updated_at=now() WHERE id=:id"),
        {"ev": json.dumps(events), "id": robin_id},
    )
    session.commit()


# ── Task ──────────────────────────────────────────────────────────────────────

@celery_app.task(
    name="ohara.tasks.research.run_robin_research",
    bind=True,
    max_retries=1,
    default_retry_delay=10,
    acks_late=True,
    queue="research",
    soft_time_limit=300,   # 5 min — web search + LLM calls
    time_limit=360,        # 6 min hard
)
def run_robin_research(self: Task, robin_id: str, island_id: str, topic: str) -> dict:
    """Run the Robin Mode autonomous research pipeline."""
    log_ctx = log.bind(robin_id=robin_id, island_id=island_id, topic=topic, task_id=self.request.id)
    log_ctx.info("robin.started")

    with _get_session() as session:
        # Mark processing
        session.execute(
            text(
                "UPDATE robin_research SET status='processing', task_id=:tid, updated_at=now() WHERE id=:id"
            ),
            {"tid": self.request.id, "id": robin_id},
        )
        session.commit()

        try:
            from ohara.core.researcher import plan_research, rank_and_select, search_question

            # ── 1. Plan ────────────────────────────────────────────────────
            log_ctx.info("robin.planning")
            _append_event(session, robin_id, {"type": "plan", "message": f"Planning research for: {topic}"})
            questions = plan_research(topic)
            _append_event(
                session, robin_id,
                {"type": "questions", "message": f"Generated {len(questions)} sub-questions", "questions": questions},
            )
            log_ctx.info("robin.planned", question_count=len(questions))

            # ── 2. Search ──────────────────────────────────────────────────
            all_results: list[dict] = []
            for i, q in enumerate(questions):
                log_ctx.info("robin.searching", question=q, idx=i)
                _append_event(session, robin_id, {"type": "search", "message": f"Searching: {q}"})
                results = search_question(q, topic)
                all_results.extend(results)
                _append_event(
                    session, robin_id,
                    {"type": "results", "message": f"Found {len(results)} results", "question": q},
                )

            # ── 3. Rank & select URLs ──────────────────────────────────────
            _append_event(session, robin_id, {"type": "rank", "message": "Selecting best sources…"})
            selected = rank_and_select(topic, all_results)
            log_ctx.info("robin.selected", count=len(selected))

            if not selected:
                _append_event(session, robin_id, {"type": "warn", "message": "No suitable URLs found. Try a different topic."})
                session.execute(
                    text("UPDATE robin_research SET status='complete', sources_added=0, updated_at=now() WHERE id=:id"),
                    {"id": robin_id},
                )
                session.commit()
                return {"sources_added": 0}

            # ── 4. Create Source rows + fire ingest tasks ──────────────────
            sources_added = 0
            for item in selected:
                url = item["url"]
                title = item.get("title") or url[:100]
                try:
                    src_id = str(uuid.uuid4())
                    session.execute(
                        text(
                            "INSERT INTO sources "
                            "(id, island_id, source_type, title, location, status) "
                            "VALUES (:id, :iid, 'url', :title, :loc, 'pending')"
                        ),
                        {"id": src_id, "iid": island_id, "title": title, "loc": url},
                    )
                    session.commit()

                    from ohara.tasks.ingest import ingest_source

                    ingest_source.delay(src_id)
                    sources_added += 1
                    _append_event(
                        session, robin_id,
                        {"type": "ingest", "message": f"Queued: {title}", "url": url, "source_id": src_id},
                    )
                except Exception as insert_exc:
                    log_ctx.warning("robin.insert_failed", url=url, error=str(insert_exc))

            # ── 5. Complete ────────────────────────────────────────────────
            _append_event(
                session, robin_id,
                {"type": "complete", "message": f"Robin Mode done — {sources_added} sources queued for ingest."},
            )
            session.execute(
                text(
                    "UPDATE robin_research SET status='complete', sources_added=:n, updated_at=now() WHERE id=:id"
                ),
                {"n": sources_added, "id": robin_id},
            )
            session.commit()
            log_ctx.info("robin.complete", sources_added=sources_added)
            return {"sources_added": sources_added}

        except Exception as exc:
            log_ctx.exception("robin.failed", error=str(exc))
            _append_event(session, robin_id, {"type": "error", "message": str(exc)[:500]})
            session.execute(
                text("UPDATE robin_research SET status='error', updated_at=now() WHERE id=:id"),
                {"id": robin_id},
            )
            session.commit()
            raise self.retry(exc=exc)
