"""Gate 9 tests — docx/pptx ingest adapters, source retry, briefing shape."""
from __future__ import annotations

import io
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ohara.db.models import Base, Island, Source, SourceStatus
from ohara.db.session import get_session
from ohara.main import app

# ---------------------------------------------------------------------------
# In-memory SQLite engine — same pattern as Gate 8
# ---------------------------------------------------------------------------
TEST_DB = "sqlite+aiosqlite:///:memory:"
engine = create_async_engine(TEST_DB, echo=False)
TestSession = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def _override_session():
    async with TestSession() as s:
        yield s


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    app.dependency_overrides[get_session] = _override_session
    yield
    app.dependency_overrides.pop(get_session, None)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def async_client():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


@pytest_asyncio.fixture
async def db_island() -> str:
    async with TestSession() as sess:
        island = Island(name="Raftel")
        sess.add(island)
        await sess.commit()
        await sess.refresh(island)
        return str(island.id)


# ---------------------------------------------------------------------------
# Helpers — minimal in-memory DOCX / PPTX byte streams
# ---------------------------------------------------------------------------


def _make_docx_bytes() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading("Chapter 1", level=1)
    doc.add_paragraph("Grand Line is vast and full of mystery.")
    doc.add_paragraph("The Straw Hats seek the One Piece.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pptx_bytes() -> bytes:
    from pptx import Presentation

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "Straw Hat Fleet"
    slide.placeholders[1].text = "Ten commanders of the future Pirate King."
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. parse_docx adapter unit tests
# ---------------------------------------------------------------------------


def test_parse_docx_returns_chunks(tmp_path: Path):
    from ohara.ingest.base import RawChunk
    from ohara.ingest.docx import parse_docx

    docx_path = tmp_path / "test.docx"
    docx_path.write_bytes(_make_docx_bytes())

    source_id = str(uuid.uuid4())
    chunks = parse_docx(str(docx_path), source_id)

    assert len(chunks) >= 1
    assert all(isinstance(c, RawChunk) for c in chunks)
    # source_id lives in metadata
    assert all(c.metadata.get("source_id") == source_id for c in chunks)
    # Text must be non-empty
    assert all(c.text.strip() for c in chunks)
    combined = " ".join(c.text for c in chunks)
    assert "Grand Line" in combined


def test_parse_docx_no_empty_chunks(tmp_path: Path):
    from docx import Document

    from ohara.ingest.docx import parse_docx

    doc = Document()
    doc.add_paragraph("")
    doc.add_paragraph("Real content here.")
    doc.add_paragraph("")
    buf = io.BytesIO()
    doc.save(buf)
    path = tmp_path / "sparse.docx"
    path.write_bytes(buf.getvalue())

    chunks = parse_docx(str(path), str(uuid.uuid4()))
    assert len(chunks) >= 1
    assert all(c.text.strip() for c in chunks)


# ---------------------------------------------------------------------------
# 2. parse_pptx adapter unit tests
# ---------------------------------------------------------------------------


def test_parse_pptx_returns_chunks(tmp_path: Path):
    from ohara.ingest.base import RawChunk
    from ohara.ingest.pptx import parse_pptx

    pptx_path = tmp_path / "test.pptx"
    pptx_path.write_bytes(_make_pptx_bytes())

    source_id = str(uuid.uuid4())
    chunks = parse_pptx(str(pptx_path), source_id)

    assert len(chunks) >= 1
    assert all(isinstance(c, RawChunk) for c in chunks)
    assert all(c.metadata.get("source_id") == source_id for c in chunks)
    combined = " ".join(c.text for c in chunks)
    assert "Straw Hat" in combined


def test_parse_pptx_no_empty_chunks(tmp_path: Path):
    from pptx import Presentation

    from ohara.ingest.pptx import parse_pptx

    prs = Presentation()
    # Blank slide (no text)
    prs.slides.add_slide(prs.slide_layouts[6])
    # Slide with text
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "Actual content"
    buf = io.BytesIO()
    prs.save(buf)
    path = tmp_path / "sparse.pptx"
    path.write_bytes(buf.getvalue())

    chunks = parse_pptx(str(path), str(uuid.uuid4()))
    assert len(chunks) >= 1
    assert all(c.text.strip() for c in chunks)


# ---------------------------------------------------------------------------
# 3. API — upload document endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_upload_docx(async_client: AsyncClient, db_island: str):
    docx_bytes = _make_docx_bytes()
    with patch("ohara.routers.sources.ingest_source") as mock_task:
        mock_task.delay = MagicMock(return_value=MagicMock(id="task-doc-1"))
        resp = await async_client.post(
            f"/api/islands/{db_island}/sources/upload/document",
            files={
                "file": (
                    "manuscript.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            data={"title": "My DOCX"},
        )

    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["source_type"] == "docx"
    assert body["status"] == "pending"
    assert body["title"] == "My DOCX"


@pytest.mark.asyncio
async def test_upload_pptx(async_client: AsyncClient, db_island: str):
    pptx_bytes = _make_pptx_bytes()
    with patch("ohara.routers.sources.ingest_source") as mock_task:
        mock_task.delay = MagicMock(return_value=MagicMock(id="task-pptx-1"))
        resp = await async_client.post(
            f"/api/islands/{db_island}/sources/upload/document",
            files={
                "file": (
                    "slides.pptx",
                    pptx_bytes,
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                )
            },
        )

    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["source_type"] == "pptx"
    assert body["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_document_bad_ext(async_client: AsyncClient, db_island: str):
    resp = await async_client.post(
        f"/api/islands/{db_island}/sources/upload/document",
        files={"file": ("readme.md", b"# hello", "text/markdown")},
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"].lower()
    assert "docx" in detail or "pptx" in detail


# ---------------------------------------------------------------------------
# 4. API — retry endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retry_error_source(async_client: AsyncClient, db_island: str):
    # Create a source via the generic source endpoint (mock Celery to avoid Redis)
    with patch("ohara.routers.sources.ingest_source") as mock_create:
        mock_create.delay = MagicMock(return_value=MagicMock(id="create-task-1"))
        create_resp = await async_client.post(
            f"/api/islands/{db_island}/sources",
            json={"source_type": "paste", "content": "Luffy will become King of the Pirates.", "title": "Manifesto"},
        )
    assert create_resp.status_code in (201, 202), create_resp.text
    src_id = create_resp.json()["id"]

    # Force status to error via direct DB
    async with TestSession() as session:
        src = await session.get(Source, uuid.UUID(src_id))
        src.status = SourceStatus.error
        src.error_message = "Simulated ingest failure"
        session.add(src)
        await session.commit()

    with patch("ohara.routers.sources.ingest_source") as mock_task:
        mock_task.delay = MagicMock(return_value=MagicMock(id="retry-task-1"))
        retry_resp = await async_client.post(
            f"/api/islands/{db_island}/sources/{src_id}/retry",
        )

    assert retry_resp.status_code == 200, retry_resp.text
    body = retry_resp.json()
    assert body["status"] == "pending"
    assert body["error_message"] in (None, "")


@pytest.mark.asyncio
async def test_retry_non_error_source_409(async_client: AsyncClient, db_island: str):
    with patch("ohara.routers.sources.ingest_source") as mock_create:
        mock_create.delay = MagicMock(return_value=MagicMock(id="create-task-2"))
        create_resp = await async_client.post(
            f"/api/islands/{db_island}/sources",
            json={"source_type": "paste", "content": "Zoro aims for world's best swordsman.", "title": "Zoro"},
        )
    src_id = create_resp.json()["id"]
    # Source is in 'pending' — retry should 409
    resp = await async_client.post(
        f"/api/islands/{db_island}/sources/{src_id}/retry",
    )
    assert resp.status_code == 409
    assert "error" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_retry_nonexistent_source_404(async_client: AsyncClient, db_island: str):
    resp = await async_client.post(
        f"/api/islands/{db_island}/sources/{uuid.uuid4()}/retry",
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 5. Briefing shape (regression guard)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_briefing_list_shape(async_client: AsyncClient, db_island: str):
    resp = await async_client.get(f"/api/islands/{db_island}/briefings")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_briefing_has_required_fields(async_client: AsyncClient, db_island: str):
    # Create a source, trigger a briefing (mock Celery), verify response shape
    with patch("ohara.routers.sources.ingest_source") as mock_create:
        mock_create.delay = MagicMock(return_value=MagicMock(id="create-task-3"))
        paste_resp = await async_client.post(
            f"/api/islands/{db_island}/sources",
            json={"source_type": "paste", "content": "Nami is the navigator of the Straw Hats.", "title": "Navigator"},
        )
    src_id = paste_resp.json()["id"]

    with patch("ohara.tasks.briefing.generate_briefing") as mock_gen:
        mock_gen.delay = MagicMock(return_value=MagicMock(id="brief-task-1"))
        trig = await async_client.post(
            f"/api/islands/{db_island}/briefings/{src_id}",
        )
    assert trig.status_code in (200, 201, 202)

    list_resp = await async_client.get(f"/api/islands/{db_island}/briefings")
    assert list_resp.status_code == 200
    items = list_resp.json()
    if items:
        b = items[0]
        for field in ("id", "source_id", "status", "created_at"):
            assert field in b, f"Missing field '{field}' in briefing response"
