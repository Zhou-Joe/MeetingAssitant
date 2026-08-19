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
import wave
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import Meeting, Utterance
from app.services.asr_client import AsrResult, get_asr_client
from app.services.translator import get_translator

router = APIRouter()
logger = logging.getLogger(__name__)


async def _translate_and_send(
    meeting_id: int,
    utterance_id: int,
    text: str,
    lang: str,
    ws: WebSocket,
) -> None:
    """Translate an already-persisted utterance, update its row, notify the client.

    Runs as a background task so the transcript text reaches the user first;
    the translation arrives a moment later as a separate message. Failures
    (endpoint down, model error) are logged but never break the live session.
    """
    translation = None
    try:
        translator = get_translator()
        translation = await translator.translate(text, lang)
    except Exception as e:
        logger.warning("translation failed (utt %d): %s", utterance_id, e)

    if translation is None:
        return

    # Persist the translation.
    db = SessionLocal()
    try:
        utt = db.get(Utterance, utterance_id)
        if utt is not None:
            utt.translation = translation
            db.commit()
    finally:
        db.close()

    # Tell the client the translation is ready.
    try:
        await ws.send_json(
            {
                "type": "translation",
                "utterance_id": utterance_id,
                "translation": translation,
            }
        )
    except Exception:
        pass  # client may have disconnected; row is still updated


def _audio_path_for(meeting_id: int) -> Path:
    """Where to save the meeting's mixed-down audio for post-processing."""
    settings.audio_storage_path.mkdir(parents=True, exist_ok=True)
    return settings.audio_storage_path / f"meeting-{meeting_id}.wav"


def _write_wav(path: Path, pcm_samples: "array.array", sample_rate: int = 16000) -> None:
    """Write accumulated int16 samples to a 16kHz mono WAV."""
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_samples.tobytes())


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


def _title_suffix(frequency: Optional[str]) -> str:
    """Automatic title suffix, matched to the series' recurrence.

    weekly → W34 (ISO week) · biweekly → B17 (half-period) ·
    monthly → 2026-08 · anything else → 08-19 (plain date).
    """
    from datetime import datetime

    now = datetime.now()
    if frequency == "weekly":
        return f"W{now.isocalendar()[1]}"
    if frequency == "biweekly":
        return f"B{(now.isocalendar()[1] + 1) // 2}"
    if frequency == "monthly":
        return now.strftime("%Y-%m")
    return now.strftime("%m-%d")


@router.websocket("/ws/stream")
async def stream(
    ws: WebSocket,
    meeting_id: Optional[int] = None,
    title: str = "Live session",
    series_id: Optional[int] = None,
) -> None:
    """Live transcription websocket.

    Query params:
        meeting_id: existing meeting id to attach utterances to. If absent, one
                    is created from `title`.
        title: title for an auto-created meeting (default "Live session").
        series_id: series to create the meeting in. Its recurrence drives the
                   automatic title suffix (W## / B## / YYYY-MM).
    """
    await ws.accept()

    # Resolve / create the meeting up front so utterances always have a home.
    db = SessionLocal()
    try:
        if meeting_id is None:
            from app.models import MeetingSeries

            # Auto-append a suffix so recurring titles ("Weekly Standup") stay
            # distinguishable without the user typing it every time.
            series = db.get(MeetingSeries, series_id) if series_id else None
            date_suffix = _title_suffix(series.frequency if series else None)
            clean_title = (title or "Untitled session").strip() or "Untitled session"
            if date_suffix not in clean_title:
                clean_title = f"{clean_title} · {date_suffix}"
            meeting = Meeting(
                title=clean_title, status="live", series_id=series.id if series else None
            )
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
            clean_title = meeting.title
            meeting.status = "live"
            db.commit()
    finally:
        db.close()

    asr = get_asr_client()
    session_id = await asr.start_session()
    await ws.send_json(
        {
            "type": "ready",
            "meeting_id": meeting_id,
            "session_id": session_id,
            "title": clean_title,
        }
    )

    # Start seq from the existing utterance count (so resumed sessions continue numbering).
    db = SessionLocal()
    try:
        existing = db.query(Utterance).filter(Utterance.meeting_id == meeting_id).count()
    finally:
        db.close()
    seq = existing  # utterance sequence counter for this meeting
    # Accumulated raw PCM for post-meeting diarization. array('h') not list:
    # a 50-minute meeting is ~48M samples — Python ints would cost >1.5 GB,
    # a typed array costs ~96 MB and writes the WAV far faster.
    from array import array

    audio_buffer = array("h")
    translate_enabled = True  # toggled by client via text messages

    async def handle_result(result: AsrResult) -> None:
        nonlocal seq
        if result.is_final:
            if not result.text:
                return  # skip empty finals (e.g. VAD boundary with no speech)
            seq += 1
            # Persist the utterance first (fast, no LLM), then send the text
            # to the client immediately so it shows up without waiting for the
            # translation. Translation runs after and updates the row + client.
            db = SessionLocal()
            try:
                utt = Utterance(
                    meeting_id=meeting_id,
                    seq=seq,
                    start_ts=result.start_ts,
                    end_ts=result.end_ts,
                    text=result.text,
                    lang=result.lang,
                    translation=None,
                    speaker_label=None,
                    is_final=True,
                )
                db.add(utt)
                db.commit()
                db.refresh(utt)
            finally:
                db.close()

            # Send transcript text immediately (no translation yet).
            try:
                await ws.send_json(
                    {
                        "type": "final",
                        "utterance_id": utt.id,
                        "text": result.text,
                        "lang": result.lang,
                        "translation": None,  # arrives in a follow-up message
                        "start_ts": result.start_ts,
                        "end_ts": result.end_ts,
                    }
                )
            except Exception:
                logger.info("ws send failed (client gone?) — utterance still persisted")

            # Translate in the background only if the client hasn't turned it off.
            if translate_enabled:
                asyncio.create_task(_translate_and_send(meeting_id, utt.id, result.text, result.lang, ws))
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

    # If no audio arrives for this long, flush whatever's buffered in the ASR.
    # This is what makes the LAST sentence of a meeting show up live — without
    # it, the final utterance is stuck in the buffer until someone speaks again
    # (closing the segment via VAD) or the user hits Stop.
    _INACTIVITY_FLUSH_SEC = 1.5

    try:
        while True:
            try:
                msg = await asyncio.wait_for(
                    ws.receive(), timeout=_INACTIVITY_FLUSH_SEC
                )
            except asyncio.TimeoutError:
                # No audio for a while — speaker paused or stopped. Flush the
                # currently-growing segment so it shows up live.
                async for result in asr.flush_pending(session_id):
                    await handle_result(result)
                continue
            if msg["type"] == "websocket.disconnect":
                break
            # Text frames are control messages from the client.
            if msg.get("text"):
                try:
                    ctrl = json.loads(msg["text"])
                    if ctrl.get("type") == "translate" and "enabled" in ctrl:
                        translate_enabled = bool(ctrl["enabled"])
                except (json.JSONDecodeError, TypeError):
                    pass
                continue
            if "bytes" not in msg or msg["bytes"] is None:
                continue
            audio = msg["bytes"]
            # Accumulate raw PCM for post-meeting diarization. The frames are
            # little-endian int16 — array('h') on little-endian hosts (arm64/
            # x86) ingests them directly with zero per-sample conversion.
            if len(audio) % 2 == 0:
                audio_buffer.frombytes(audio)
            else:
                audio_buffer.frombytes(audio[:-1])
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
        # Save accumulated audio for post-meeting diarization.
        if audio_buffer:
            try:
                audio_path = _audio_path_for(meeting_id)
                _write_wav(audio_path, audio_buffer)
                # Persist the path on the meeting row.
                db = SessionLocal()
                try:
                    m = db.get(Meeting, meeting_id)
                    if m is not None:
                        m.audio_path = str(audio_path)
                        db.commit()
                finally:
                    db.close()
                logger.info("saved %d samples to %s", len(audio_buffer), audio_path)
            except Exception as e:
                logger.warning("audio save failed: %s", e)
        await _mark_meeting_done(meeting_id)
        try:
            await ws.close()
        except Exception:
            pass
