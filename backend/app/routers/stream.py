"""WebSocket stream — the heart of the live session.

Flow:
    browser mic → 16kHz PCM chunks → this WS endpoint
        → AsrClient.feed()  (stub on Mac, FunASR on GPU host)
        → partial/final AsrResult
        → on final: Translator.translate() → persist Utterance to DB
        → emit JSON to browser: {text, lang, translation, is_final, ...}

Wire protocol (server → client), JSON:
    {"type": "ready", "meeting_id": 1, "session_id": "..."}
    {"type": "partial", "text": "...", "lang": "zh", "start_ts": 1.2}
    {"type": "final",
     "utterance_id": 42, "text": "...", "lang": "zh",
     "translation": "...", "start_ts": 1.2, "end_ts": 4.5}

Wire protocol (client → server): binary 16kHz mono PCM frames.
On close, flush remaining ASR results then mark the meeting done.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Meeting, Utterance
from app.services.asr_client import AsrResult, get_asr_client
from app.services.translator import get_translator

router = APIRouter()
logger = logging.getLogger(__name__)


async def _persist_and_translate(
    meeting_id: int, result: AsrResult, seq: int
) -> dict[str, Any]:
    """Translate a final utterance, persist it, return the payload for the client."""
    translation = None
    try:
        translator = get_translator()
        translation = await translator.translate(result.text, result.lang)
    except Exception as e:  # translation is best-effort
        logger.warning("translation failed: %s", e)

    # Separate DB session outside the request scope (we're in a websocket).
    db = SessionLocal()
    try:
        utt = Utterance(
            meeting_id=meeting_id,
            seq=seq,
            start_ts=result.start_ts,
            end_ts=result.end_ts,
            text=result.text,
            lang=result.lang,
            translation=translation,
            speaker_label=None,
            is_final=True,
        )
        db.add(utt)
        db.commit()
        db.refresh(utt)
        return {
            "type": "final",
            "utterance_id": utt.id,
            "text": result.text,
            "lang": result.lang,
            "translation": translation,
            "start_ts": result.start_ts,
            "end_ts": result.end_ts,
        }
    finally:
        db.close()


async def _mark_meeting_done(meeting_id: int) -> None:
    from datetime import datetime

    db = SessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if meeting is not None:
            meeting.status = "done"
            meeting.ended_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()


@router.websocket("/ws/stream")
async def stream(
    ws: WebSocket,
    meeting_id: Optional[int] = None,
    title: str = "Live session",
) -> None:
    """Live transcription websocket.

    Query params:
        meeting_id: existing meeting id to attach utterances to. If absent, one
                    is created from `title`.
        title: title for an auto-created meeting (default "Live session").
    """
    await ws.accept()

    # Resolve / create the meeting up front so utterances always have a home.
    db = SessionLocal()
    try:
        if meeting_id is None:
            meeting = Meeting(title=title, status="live")
            db.add(meeting)
            db.commit()
            db.refresh(meeting)
            meeting_id = meeting.id
        else:
            meeting = db.get(Meeting, meeting_id)
            if meeting is None:
                await ws.send_json({"type": "error", "message": "meeting not found"})
                await ws.close()
                return
            meeting.status = "live"
            db.commit()
    finally:
        db.close()

    asr = get_asr_client()
    session_id = await asr.start_session()
    await ws.send_json(
        {"type": "ready", "meeting_id": meeting_id, "session_id": session_id}
    )

    seq = 0  # utterance sequence counter for this meeting

    async def handle_result(result: AsrResult) -> None:
        nonlocal seq
        if result.is_final:
            if not result.text:
                return  # skip empty finals (e.g. VAD boundary with no speech)
            seq += 1
            payload = await _persist_and_translate(meeting_id, result, seq)
            try:
                await ws.send_json(payload)
            except Exception:
                # Client may have disconnected during the post-session flush.
                # Persist still happened; don't let this abort remaining flushes.
                logger.info("ws send failed (client gone?) — utterance still persisted")
        else:
            try:
                await ws.send_json(
                    {
                        "type": "partial",
                        "text": result.text,
                        "lang": result.lang,
                        "start_ts": result.start_ts,
                        "end_ts": result.end_ts,
                    }
                )
            except Exception:
                pass

    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if "bytes" not in msg or msg["bytes"] is None:
                # ignore text frames (control messages) for now
                continue
            audio = msg["bytes"]
            async for result in asr.feed(session_id, audio):
                await handle_result(result)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.exception("stream error: %s", e)
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        # Flush any final results the ASR has buffered.
        try:
            async for result in asr.end_session(session_id):
                await handle_result(result)
        except Exception as e:
            logger.warning("end_session flush failed: %s", e)
        await _mark_meeting_done(meeting_id)
        try:
            await ws.close()
        except Exception:
            pass
