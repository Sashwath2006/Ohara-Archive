"""Router: knowledge graph endpoints.

Routes on /api/islands:
  POST   /{id}/graph        → trigger rebuild (202)
  GET    /{id}/graph        → current status + graph data
"""

from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.db.models import Island, KnowledgeGraph
from ohara.db.session import get_session

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/islands", tags=["graph"])


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class GraphNode(BaseModel):
    id: str
    label: str
    sources: list[str] = []


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    color: str = "#94a3b8"


class GraphTriggerOut(BaseModel):
    task_id: str
    status: str


class GraphOut(BaseModel):
    id: str
    island_id: str
    status: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    error_message: str | None = None
    created_at: str
    updated_at: str


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post(
    "/{island_id}/graph",
    response_model=GraphTriggerOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_graph(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> GraphTriggerOut:
    """Trigger a knowledge graph rebuild for an island."""
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")

    from ohara.tasks.graph import build_graph_task

    task = build_graph_task.delay(str(island_id))
    log.info("graph.trigger", island_id=str(island_id), task_id=task.id)
    return GraphTriggerOut(task_id=task.id, status="processing")


@router.get("/{island_id}/graph", response_model=GraphOut)
async def get_graph(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> GraphOut:
    """Get the current knowledge graph for an island."""
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")

    result = await session.execute(
        select(KnowledgeGraph).where(KnowledgeGraph.island_id == island_id)
    )
    kg = result.scalar_one_or_none()
    if not kg:
        raise HTTPException(status_code=404, detail="Graph not built yet")

    return GraphOut(
        id=str(kg.id),
        island_id=str(kg.island_id),
        status=kg.status,
        nodes=[GraphNode(**n) for n in (kg.nodes or [])],
        edges=[GraphEdge(**e) for e in (kg.edges or [])],
        error_message=kg.error_message or None,
        created_at=kg.created_at.isoformat(),
        updated_at=kg.updated_at.isoformat(),
    )
