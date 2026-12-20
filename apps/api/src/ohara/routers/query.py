"""Router: /api/islands/{island_id}/query — RAG Q&A with SSE streaming."""

from __future__ import annotations

import json
import uuid

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.core.limiter import limiter
from ohara.core.config import settings
from ohara.db.models import Conversation, Message
from ohara.db.session import get_session
from ohara.schemas.query import QueryRequest

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/islands/{island_id}", tags=["query"])


@router.post("/query")
@limiter.limit("20/minute")
async def query_island(
    request: Request,
    island_id: uuid.UUID,
    body: QueryRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    RAG Q&A pipeline — streams the answer as Server-Sent Events.

    Event types:
      data: {"type": "citation",   "citations": [...]}
      data: {"type": "token",      "token": "..."}
      data: {"type": "done",       "conversation_id": "..."}
      data: {"type": "error",      "message": "..."}
    """
    log.bind(island_id=str(island_id), question_len=len(body.question))

    # ── Resolve / create conversation ─────────────────────────────────────
    if body.conversation_id:
        conversation = await session.get(Conversation, body.conversation_id)
        if not conversation or conversation.island_id != island_id:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conversation = Conversation(island_id=island_id)
        session.add(conversation)
        await session.commit()
        await session.refresh(conversation)

    str(conversation.id)

    # Save the user message
    user_msg = Message(
        conversation_id=conversation.id,
        role="user",
        content=body.question,
        citations=[],
    )
    session.add(user_msg)
    await session.commit()

    return StreamingResponse(
        _stream_answer(session, str(island_id), body, conversation),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


async def _stream_answer(session: AsyncSession, island_id: str, body: QueryRequest, conversation):
    """Generator — yields SSE-formatted strings."""
    import httpx
    import openai

    from ohara.core.context_builder import build_context, build_messages
    from ohara.core.embedder import embed_async
    from ohara.core.reranker import rerank
    from ohara.core.retriever import retrieve

    conversation_id = str(conversation.id)

    def _sse(payload: dict) -> str:
        return f"data: {json.dumps(payload)}\n\n"

    try:
        # ── 1. Embed question ────────────────────────────────────────────
        log.debug("query.embedding", island_id=island_id)
        q_embeddings = await embed_async([body.question])
        q_vec = q_embeddings[0]

        # ── 2. Retrieve ──────────────────────────────────────────────────
        top_k = body.top_k or settings.ANN_TOP_K
        hits = retrieve(island_id, q_vec, top_k=top_k)

        if not hits:
            yield _sse({"type": "error", "message": "No documents found in this island yet."})
            return

        # ── 3. Rerank ────────────────────────────────────────────────────
        ranked = rerank(body.question, hits)

        # ── 4. Build context ─────────────────────────────────────────────
        context_str, citations = build_context(ranked)

        # Emit citations first so the client can render chips immediately
        yield _sse({"type": "citations", "citations": citations})

        # ── 5. Build history ─────────────────────────────────────────────
        # Last 6 messages for context window (keep it tight)
        from sqlalchemy import select

        from ohara.db.models import Message as Msg
        hist_result = await session.execute(
            select(Msg)
            .where(Msg.conversation_id == conversation.id)
            .order_by(Msg.created_at.desc())
            .limit(6)
        )
        history_rows = list(reversed(hist_result.scalars().all()))
        history = [{"role": m.role, "content": m.content} for m in history_rows]

        messages = build_messages(body.question, context_str, history)

        # ── 6. Stream LLM ────────────────────────────────────────────────
        answer_tokens: list[str] = []

        if settings.OHARA_MODE == "cloud":
            async_client = openai.AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            stream = await async_client.chat.completions.create(
                model=settings.OPENAI_CHAT_MODEL,
                messages=messages,  # type: ignore[arg-type]
                temperature=0.3,
                max_tokens=1500,
                stream=True,
            )
            async for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    answer_tokens.append(delta)
                    yield _sse({"type": "token", "token": delta})
        else:
            # Ollama streaming
            async with httpx.AsyncClient(timeout=120) as client:
                async with client.stream(
                    "POST",
                    f"{settings.OLLAMA_BASE_URL}/api/chat",
                    json={
                        "model": settings.OLLAMA_CHAT_MODEL,
                        "messages": messages,
                        "stream": True,
                    },
                ) as resp:
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        token = obj.get("message", {}).get("content", "")
                        if token:
                            answer_tokens.append(token)
                            yield _sse({"type": "token", "token": token})

        full_answer = "".join(answer_tokens)

        # ── 7. Persist assistant message ─────────────────────────────────
        assistant_msg = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=full_answer,
            citations=citations,
        )
        session.add(assistant_msg)
        await session.commit()

        yield _sse({"type": "done", "conversation_id": conversation_id})

    except Exception as exc:
        log.exception("query.stream_error", error=str(exc))
        yield _sse({"type": "error", "message": str(exc)})


@router.get("/conversations")
async def list_conversations(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    from sqlalchemy import select

    result = await session.execute(
        select(Conversation)
        .where(Conversation.island_id == island_id)
        .order_by(Conversation.created_at.desc())
    )
    return result.scalars().all()
