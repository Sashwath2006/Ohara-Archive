"""Core: stitch TTS audio clips into a single mp3.

Each dialogue turn is sent to OpenAI TTS.
Robin → voice "nova" (calm, scholarly)
Nami  → voice "shimmer" (bright, inquisitive)

Clips are stitched together using pydub with a short silence between turns.
Returns raw mp3 bytes.
"""

from __future__ import annotations

import io
import os
from typing import Any

import structlog

from ohara.core.config import settings

log = structlog.get_logger(__name__)

_VOICE_MAP = {
    "robin": "nova",
    "nami": "shimmer",
}

_SILENCE_MS = 600  # silence between turns


def _tts_line(client: "Any", text: str, voice: str) -> bytes:
    """Call OpenAI TTS for one line, return mp3 bytes."""
    response = client.audio.speech.create(
        model="tts-1",
        voice=voice,  # type: ignore[arg-type]
        input=text,
        response_format="mp3",
    )
    return response.content


def stitch_audio(script: list[dict]) -> bytes:
    """Generate TTS for each turn and stitch into one mp3.

    Args:
        script: list of {"speaker": "robin"|"nami", "text": "..."}

    Returns:
        Raw mp3 bytes of the stitched audio.
    """
    try:
        from pydub import AudioSegment  # type: ignore[import-untyped]
    except ImportError as e:
        raise RuntimeError(
            "pydub is required for audio stitching. "
            "Install it with: uv pip install pydub"
        ) from e

    from openai import OpenAI  # noqa: PLC0415 — intentional lazy import
    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    silence = AudioSegment.silent(duration=_SILENCE_MS)

    segments: list[AudioSegment] = []

    for i, turn in enumerate(script):
        speaker = turn.get("speaker", "robin")
        text = turn.get("text", "").strip()
        if not text:
            continue

        voice = _VOICE_MAP.get(speaker, "nova")
        log.info("stitcher.tts_line", turn=i + 1, speaker=speaker, voice=voice)

        mp3_bytes = _tts_line(client, text, voice)

        # pydub reads from a file-like object
        seg = AudioSegment.from_file(io.BytesIO(mp3_bytes), format="mp3")
        segments.append(seg)
        if i < len(script) - 1:
            segments.append(silence)

    if not segments:
        raise ValueError("No audio segments generated — empty script?")

    combined = segments[0]
    for seg in segments[1:]:
        combined = combined + seg

    # Export to bytes
    buf = io.BytesIO()
    combined.export(buf, format="mp3")
    mp3_data = buf.getvalue()

    log.info(
        "stitcher.done",
        turns=len(script),
        duration_s=round(len(combined) / 1000, 1),
        bytes=len(mp3_data),
    )
    return mp3_data


def save_audio(mp3_bytes: bytes, debate_id: str, audio_dir: str) -> str:
    """Write mp3 bytes to disk and return the absolute file path."""
    os.makedirs(audio_dir, exist_ok=True)
    path = os.path.join(audio_dir, f"{debate_id}.mp3")
    with open(path, "wb") as f:
        f.write(mp3_bytes)
    log.info("stitcher.saved", path=path, bytes=len(mp3_bytes))
    return path
