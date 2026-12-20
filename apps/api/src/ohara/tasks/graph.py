"""Celery task: build / refresh the knowledge graph for an island.

Pipeline:
  1. Load all island source chunks from ChromaDB
  2. Extract concept triples via LLM (graph_builder)
  3. Build node/edge graph
  4. Persist to KnowledgeGraph row
  5. Mark status = complete
"""

from __future__ import annotations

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


# ── Task ──────────────────────────────────────────────────────────────────────

@celery_app.task(
    name="ohara.tasks.graph.build_graph_task",
    bind=True,
    max_retries=2,
    default_retry_delay=20,
    acks_late=True,
    queue="graph",
    soft_time_limit=240,   # 4 min
    time_limit=300,        # 5 min hard
)
def build_graph_task(self: Task, island_id: str) -> dict:
    """Build / refresh the knowledge graph for an island."""
    import json

    log_ctx = log.bind(island_id=island_id, task_id=self.request.id)
    log_ctx.info("graph.task.started")

    with _get_session() as session:
        # ── 1. Upsert KnowledgeGraph row (processing) ──────────────────────
        existing = session.execute(
            text("SELECT id FROM knowledge_graphs WHERE island_id = :iid"),
            {"iid": island_id},
        ).mappings().first()

        if existing:
            kg_id = existing["id"]
            session.execute(
                text(
                    "UPDATE knowledge_graphs SET status='processing', task_id=:tid, "
                    "updated_at=now() WHERE id=:id"
                ),
                {"tid": self.request.id, "id": str(kg_id)},
            )
        else:
            session.execute(
                text(
                    "INSERT INTO knowledge_graphs (island_id, nodes, edges, status, task_id) "
                    "VALUES (:iid, :nodes, :edges, 'processing', :tid)"
                ),
                {
                    "iid": island_id,
                    "nodes": json.dumps([]),
                    "edges": json.dumps([]),
                    "tid": self.request.id,
                },
            )
        session.commit()

        try:
            # ── 2. Fetch chunks from ChromaDB ──────────────────────────────
            log_ctx.info("graph.task.fetching_chunks")
            from ohara.core.vectorstore import get_all_chunks

            chunks_data = get_all_chunks(island_id, limit=50)
            chunks = [c["text"] for c in chunks_data]
            log_ctx.info("graph.task.chunks_fetched", count=len(chunks))

            if not chunks:
                _mark_done(session, island_id, [], [], "complete")
                return {"nodes": 0, "edges": 0}

            # ── 3. Build chunk→source mapping ──────────────────────────────
            chunk_to_source = {
                i: c.get("source_id", "") for i, c in enumerate(chunks_data)
            }

            # ── 4. Extract triples ─────────────────────────────────────────
            log_ctx.info("graph.task.extracting_triples")
            from ohara.core.graph_builder import build_graph, extract_triples

            triples = extract_triples(chunks)

            # ── 5. Build graph ─────────────────────────────────────────────
            graph = build_graph(triples, chunk_to_source)
            log_ctx.info(
                "graph.task.built",
                nodes=len(graph["nodes"]),
                edges=len(graph["edges"]),
            )

            # ── 6. Persist ─────────────────────────────────────────────────
            _mark_done(session, island_id, graph["nodes"], graph["edges"], "complete")
            return {"nodes": len(graph["nodes"]), "edges": len(graph["edges"])}

        except Exception as exc:
            log_ctx.exception("graph.task.failed", error=str(exc))
            _mark_done(session, island_id, [], [], "error", str(exc)[:1000])
            raise self.retry(exc=exc)


def _mark_done(
    session: Session,
    island_id: str,
    nodes: list,
    edges: list,
    status: str,
    error: str = "",
) -> None:
    import json

    session.execute(
        text(
            "UPDATE knowledge_graphs SET nodes=:nodes, edges=:edges, status=:status, "
            "error_message=:err, updated_at=now() WHERE island_id=:iid"
        ),
        {
            "nodes": json.dumps(nodes),
            "edges": json.dumps(edges),
            "status": status,
            "err": error,
            "iid": island_id,
        },
    )
    session.commit()
