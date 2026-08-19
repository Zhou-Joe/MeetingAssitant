"""Meeting Series REST routes — group recurring meetings + series-level summary."""

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_serializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Meeting, MeetingSeries, Utterance
from app.timeutil import iso_utc, to_local

router = APIRouter(prefix="/api/series", tags=["series"])


VALID_FREQUENCIES = {"weekly", "biweekly", "monthly", None, ""}


class SeriesCreate(BaseModel):
    title: str
    description: str = ""
    frequency: Optional[str] = None  # weekly | biweekly | monthly | none


class SeriesOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    summary: Optional[str]
    frequency: Optional[str] = None
    created_at: datetime
    meeting_count: int = 0

    model_config = {"from_attributes": True}

    @field_serializer("created_at")
    def _ser_utc(self, value: Optional[datetime]) -> Optional[str]:
        return iso_utc(value)


@router.get("", response_model=list[SeriesOut])
def list_series(db: Session = Depends(get_db)) -> list[dict]:
    series_list = db.scalars(select(MeetingSeries).order_by(MeetingSeries.created_at.desc())).all()
    out = []
    for s in series_list:
        out.append(
            {
                "id": s.id,
                "title": s.title,
                "description": s.description,
                "summary": s.summary,
                "frequency": s.frequency,
                "created_at": s.created_at,
                "meeting_count": len(s.meetings),
            }
        )
    return out


@router.post("", response_model=SeriesOut, status_code=201)
def create_series(payload: SeriesCreate, db: Session = Depends(get_db)) -> dict:
    freq = payload.frequency or None
    if freq not in VALID_FREQUENCIES:
        raise HTTPException(400, f"frequency must be weekly|biweekly|monthly|none")
    s = MeetingSeries(
        title=payload.title, description=payload.description or None, frequency=freq
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return {
        "id": s.id,
        "title": s.title,
        "description": s.description,
        "summary": s.summary,
        "frequency": s.frequency,
        "created_at": s.created_at,
        "meeting_count": 0,
    }


@router.get("/{series_id}")
def get_series(series_id: int, db: Session = Depends(get_db)) -> dict:
    s = db.get(MeetingSeries, series_id)
    if s is None:
        raise HTTPException(404, "Series not found")
    meetings = db.scalars(
        select(Meeting).where(Meeting.series_id == series_id).order_by(Meeting.started_at)
    ).all()
    return {
        "id": s.id,
        "title": s.title,
        "description": s.description,
        "summary": s.summary,
        "frequency": s.frequency,
        "created_at": iso_utc(s.created_at),
        "meetings": [
            {
                "id": m.id,
                "title": m.title,
                "started_at": iso_utc(m.started_at),
                "status": m.status,
                "summary": m.summary,
            }
            for m in meetings
        ],
    }


@router.patch("/{series_id}", response_model=SeriesOut)
def update_series(series_id: int, payload: dict, db: Session = Depends(get_db)) -> dict:
    s = db.get(MeetingSeries, series_id)
    if s is None:
        raise HTTPException(404, "Series not found")
    for key in ("title", "description", "summary"):
        if key in payload:
            setattr(s, key, payload[key])
    if "frequency" in payload:
        freq = payload["frequency"] or None
        if freq not in VALID_FREQUENCIES:
            raise HTTPException(400, "frequency must be weekly|biweekly|monthly|none")
        s.frequency = freq
    db.commit()
    db.refresh(s)
    return {
        "id": s.id,
        "title": s.title,
        "description": s.description,
        "summary": s.summary,
        "frequency": s.frequency,
        "created_at": s.created_at,
        "meeting_count": len(s.meetings),
    }


@router.delete("/{series_id}", status_code=204)
def delete_series(series_id: int, db: Session = Depends(get_db)) -> None:
    s = db.get(MeetingSeries, series_id)
    if s is None:
        raise HTTPException(404, "Series not found")
    # Unassign meetings (don't delete them)
    meetings = db.scalars(select(Meeting).where(Meeting.series_id == series_id)).all()
    for m in meetings:
        m.series_id = None
    db.delete(s)
    db.commit()


def _series_meetings_data(db: Session, s: MeetingSeries) -> list[dict]:
    """Build per-meeting content for the series overview: existing summary if
    available, else the full transcript (no truncation — the LLM endpoint
    handles its own limit)."""
    meetings = db.scalars(
        select(Meeting).where(Meeting.series_id == s.id).order_by(Meeting.started_at)
    ).all()
    data: list[dict] = []
    for m in meetings:
        content = m.summary or ""
        if not content:
            utts = db.scalars(
                select(Utterance)
                .where(Utterance.meeting_id == m.id)
                .order_by(Utterance.seq)
            ).all()
            content = "\n".join(f"[{u.speaker_label or 'speaker'}] {u.text}" for u in utts)
        data.append(
            {
                "title": m.title,
                # Label with the LOCAL date (stored UTC shifts the calendar
                # day for meetings that start before 08:00 CST).
                "date": to_local(m.started_at).strftime("%Y-%m-%d") if m.started_at else "unknown",
                "summary_or_transcript": content,
            }
        )
    return data


@router.post("/{series_id}/summarize")
async def summarize_series_route(series_id: int, db: Session = Depends(get_db)) -> dict:
    """Generate a cross-meeting progress overview for this series."""
    from app.services.summarizer import summarize_series

    s = db.get(MeetingSeries, series_id)
    if s is None:
        raise HTTPException(404, "Series not found")

    meetings_data = _series_meetings_data(db, s)
    if not meetings_data:
        raise HTTPException(400, "No meetings in this series.")

    summary = await summarize_series(meetings_data)
    if summary is None:
        raise HTTPException(503, "Summary unavailable — is the translator endpoint enabled?")
    s.summary = summary
    db.commit()
    return {"series_id": series_id, "summary": summary, "meetings_analyzed": len(meetings_data)}


@router.post("/{series_id}/summarize/stream")
async def summarize_series_stream_route(series_id: int, db: Session = Depends(get_db)):
    """Streaming (SSE) variant of the series overview — emits {delta} events,
    then {done, summary}. The final text is persisted like the non-streaming
    endpoint."""
    import json as _json
    import logging

    from fastapi.responses import StreamingResponse

    from app.services.summarizer import summarize_series_stream

    logger = logging.getLogger(__name__)

    s = db.get(MeetingSeries, series_id)
    if s is None:
        raise HTTPException(404, "Series not found")

    meetings_data = _series_meetings_data(db, s)
    if not meetings_data:
        raise HTTPException(400, "No meetings in this series.")

    async def gen():
        parts: list[str] = []
        try:
            async for delta in summarize_series_stream(meetings_data):
                parts.append(delta)
                yield f"data: {_json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.exception("series summarize stream error: %s", e)
            yield f"data: {_json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
            return
        summary = "".join(parts).strip()
        if summary:
            row = db.get(MeetingSeries, series_id)
            if row is not None:
                row.summary = summary
                db.commit()
        yield f"data: {_json.dumps({'done': True, 'summary': summary}, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
