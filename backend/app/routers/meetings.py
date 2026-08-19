"""Meeting REST routes.

Phase 0: minimal CRUD to verify the scaffold. Full search/edit/export added in Phase 2.
"""

from datetime import datetime
from typing import Optional

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_serializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.models import Meeting, Utterance
from app.timeutil import iso_utc

router = APIRouter(prefix="/api/meetings", tags=["meetings"])
logger = logging.getLogger(__name__)


class MeetingCreate(BaseModel):
    title: str


class MeetingOut(BaseModel):
    id: int
    title: str
    started_at: datetime
    ended_at: Optional[datetime]
    status: str
    summary: Optional[str] = None
    series_id: Optional[int] = None

    model_config = {"from_attributes": True}

    # Stored datetimes are naive UTC; emit them with an explicit "Z" so the
    # frontend converts to the viewer's timezone instead of assuming local.
    @field_serializer("started_at", "ended_at")
    def _ser_utc(self, value: Optional[datetime]) -> Optional[str]:
        return iso_utc(value)


class UtteranceOut(BaseModel):
    id: int
    meeting_id: int
    seq: int
    start_ts: Optional[float]
    end_ts: Optional[float]
    text: str
    lang: str
    translation: Optional[str]
    speaker_label: Optional[str]
    is_final: bool

    model_config = {"from_attributes": True}


@router.get("", response_model=list[MeetingOut])
def list_meetings(db: Session = Depends(get_db)) -> list[Meeting]:
    return db.scalars(select(Meeting).order_by(Meeting.started_at.desc())).all()


@router.get("/search/all")
def search_all(q: str, db: Session = Depends(get_db)) -> dict:
    """Search utterances across ALL meetings by text or translation.

    Returns grouped results: { meeting_id, title, matches: [{utterance...}] }.
    """
    if not q.strip():
        return {"query": q, "results": []}
    pattern = f"%{q.strip()}%"
    rows = db.execute(
        select(Utterance, Meeting)
        .join(Meeting, Utterance.meeting_id == Meeting.id)
        .where(Utterance.text.like(pattern) | Utterance.translation.like(pattern))
        .order_by(Meeting.started_at.desc(), Utterance.seq)
    ).all()
    # group by meeting
    by_meeting: dict[int, dict] = {}
    for utt, meeting in rows:
        m = by_meeting.setdefault(
            meeting.id,
            {"meeting_id": meeting.id, "title": meeting.title, "started_at": iso_utc(meeting.started_at), "matches": []},
        )
        m["matches"].append(
            {
                "utterance_id": utt.id,
                "seq": utt.seq,
                "text": utt.text,
                "translation": utt.translation,
                "speaker_label": utt.speaker_label,
                "lang": utt.lang,
            }
        )
    return {"query": q, "results": list(by_meeting.values())}


@router.post("", response_model=MeetingOut, status_code=201)
def create_meeting(payload: MeetingCreate, db: Session = Depends(get_db)) -> Meeting:
    meeting = Meeting(title=payload.title, status="live")
    db.add(meeting)
    db.commit()
    db.refresh(meeting)
    return meeting


@router.get("/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: int, db: Session = Depends(get_db)) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    return meeting


@router.delete("/{meeting_id}", status_code=204)
def delete_meeting(meeting_id: int, db: Session = Depends(get_db)) -> None:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    db.delete(meeting)
    db.commit()


@router.patch("/{meeting_id}", response_model=MeetingOut)
def update_meeting(
    meeting_id: int,
    payload: dict,
    db: Session = Depends(get_db),
) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    for key in ("title", "ended_at", "status", "summary", "series_id"):
        if key in payload:
            setattr(meeting, key, payload[key])
    db.commit()
    db.refresh(meeting)
    return meeting


@router.get("/{meeting_id}/utterances", response_model=list[UtteranceOut])
def list_utterances(meeting_id: int, db: Session = Depends(get_db)) -> list[Utterance]:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    return db.scalars(
        select(Utterance).where(Utterance.meeting_id == meeting_id).order_by(Utterance.seq)
    ).all()


@router.patch("/utterances/{utterance_id}", response_model=UtteranceOut)
def update_utterance(
    utterance_id: int,
    payload: dict,
    db: Session = Depends(get_db),
) -> Utterance:
    utt = db.get(Utterance, utterance_id)
    if utt is None:
        raise HTTPException(404, "Utterance not found")
    for key in ("text", "translation", "speaker_label", "lang"):
        if key in payload:
            setattr(utt, key, payload[key])
    db.commit()
    db.refresh(utt)
    return utt


@router.post("/{meeting_id}/diarize")
async def diarize_meeting(meeting_id: int, db: Session = Depends(get_db)) -> dict:
    """Run speaker diarization on the meeting's saved audio.

    Segments the audio, clusters speakers, and assigns speaker labels to each
    utterance. If voiceprints are enrolled, clusters are matched to known names.
    Returns a summary of speakers found.
    """
    import asyncio
    import logging

    from app.services.diarizer import diarize_meeting as run_diarization

    logger = logging.getLogger(__name__)
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    if not meeting.audio_path:
        raise HTTPException(400, "No audio saved for this meeting.")

    # Run in a thread so we don't block the event loop (CPU-heavy).
    labels = await asyncio.to_thread(run_diarization, meeting_id, meeting.audio_path)
    # Count distinct speakers
    speakers = sorted(set(labels.values())) if labels else []
    return {
        "meeting_id": meeting_id,
        "utterances_labeled": len(labels),
        "speakers": speakers,
    }


@router.post("/{meeting_id}/rename-speaker")
def rename_speaker(meeting_id: int, old_label: str, new_label: str, db: Session = Depends(get_db)) -> dict:
    """Rename a speaker label across all utterances in this meeting.

    e.g. all utterances with speaker_label='speaker_0' → 'Alice'.
    """
    if not new_label.strip():
        raise HTTPException(400, "New label cannot be empty.")
    rows = db.scalars(
        select(Utterance).where(
            Utterance.meeting_id == meeting_id,
            Utterance.speaker_label == old_label,
        )
    ).all()
    for utt in rows:
        utt.speaker_label = new_label.strip()
    db.commit()
    return {"meeting_id": meeting_id, "old_label": old_label, "new_label": new_label.strip(), "updated": len(rows)}


@router.post("/{meeting_id}/reprocess")
async def reprocess_meeting(
    meeting_id: int,
    diarize: bool = True,
    translate: bool = False,
    db: Session = Depends(get_db),
) -> dict:
    """Re-segment + re-transcribe the full audio, then optionally re-diarize.

    Runs FSMN-VAD on the complete audio file (global view, not incremental),
    re-transcribes each segment with SenseVoice, replaces all utterances with
    the improved set, then re-runs speaker diarization on the new segments.

    This gives cleaner segment boundaries and better speaker attribution than
    the real-time incremental processing.
    """
    import asyncio

    from app.services.reprocess import reprocess_meeting as run_reprocess

    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    if not meeting.audio_path:
        raise HTTPException(400, "No audio saved for this meeting.")

    result = await asyncio.to_thread(
        run_reprocess, meeting_id, diarize, translate
    )

    # Optional: translate the new utterances via the LLM.
    if translate:
        from app.services.translator import get_translator

        translator = get_translator()
        db2 = SessionLocal()
        try:
            utterances = db2.scalars(
                select(Utterance).where(Utterance.meeting_id == meeting_id).order_by(Utterance.seq)
            ).all()
            for utt in utterances:
                try:
                    utt.translation = await translator.translate(utt.text, utt.lang)
                except Exception:
                    pass
            db2.commit()
        finally:
            db2.close()

    return {
        "meeting_id": meeting_id,
        "segments_found": result.segments_found,
        "utterances_created": result.utterances_created,
        "speakers": result.speakers_found,
    }


@router.post("/{meeting_id}/summarize")
async def summarize_meeting(meeting_id: int, db: Session = Depends(get_db)) -> dict:
    """Generate an LLM summary of the meeting transcript and persist it."""
    from app.services.summarizer import summarize

    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    utterances = db.scalars(
        select(Utterance).where(Utterance.meeting_id == meeting_id).order_by(Utterance.seq)
    ).all()
    if not utterances:
        raise HTTPException(400, "No utterances to summarize.")
    transcript = "\n".join(
        f"[{u.speaker_label or 'speaker'}] {u.text}" for u in utterances
    )
    summary = await summarize(transcript)
    if summary is None:
        raise HTTPException(503, "Summary unavailable — is the translator endpoint configured and enabled?")
    meeting.summary = summary
    db.commit()
    return {"meeting_id": meeting_id, "summary": summary}


@router.post("/{meeting_id}/summarize/stream")
async def summarize_meeting_stream(meeting_id: int, db: Session = Depends(get_db)):
    """Streaming (SSE) variant of summarize — emits {delta} events as the LLM
    generates, then {done, summary}. The final text is persisted like the
    non-streaming endpoint."""
    import json as _json

    from fastapi.responses import StreamingResponse

    from app.services.summarizer import summarize_stream

    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(404, "Meeting not found")
    utterances = db.scalars(
        select(Utterance).where(Utterance.meeting_id == meeting_id).order_by(Utterance.seq)
    ).all()
    if not utterances:
        raise HTTPException(400, "No utterances to summarize.")
    transcript = "\n".join(
        f"[{u.speaker_label or 'speaker'}] {u.text}" for u in utterances
    )

    async def gen():
        parts: list[str] = []
        try:
            async for delta in summarize_stream(transcript):
                parts.append(delta)
                yield f"data: {_json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.exception("summarize stream error: %s", e)
            yield f"data: {_json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
            return
        summary = "".join(parts).strip()
        if summary:
            m = db.get(Meeting, meeting_id)
            if m is not None:
                m.summary = summary
                db.commit()
        yield f"data: {_json.dumps({'done': True, 'summary': summary}, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
