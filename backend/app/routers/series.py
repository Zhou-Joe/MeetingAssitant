"""Meeting Series REST routes — group recurring meetings + series-level summary."""

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Meeting, MeetingSeries, Utterance

router = APIRouter(prefix="/api/series", tags=["series"])


class SeriesCreate(BaseModel):
    title: str
    description: str = ""


class SeriesOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    summary: Optional[str]
    created_at: datetime
    meeting_count: int = 0

    model_config = {"from_attributes": True}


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
                "created_at": s.created_at,
                "meeting_count": len(s.meetings),
            }
        )
    return out


@router.post("", response_model=SeriesOut, status_code=201)
def create_series(payload: SeriesCreate, db: Session = Depends(get_db)) -> dict:
    s = MeetingSeries(title=payload.title, description=payload.description or None)
    db.add(s)
    db.commit()
    db.refresh(s)
    return {
        "id": s.id,
        "title": s.title,
        "description": s.description,
        "summary": s.summary,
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
        "created_at": s.created_at,
        "meetings": [
            {
                "id": m.id,
                "title": m.title,
                "started_at": m.started_at.isoformat() if m.started_at else None,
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
    db.commit()
    db.refresh(s)
    return {
        "id": s.id,
        "title": s.title,
        "description": s.description,
        "summary": s.summary,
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


@router.post("/{series_id}/summarize")
async def summarize_series_route(series_id: int, db: Session = Depends(get_db)) -> dict:
    """Generate a cross-meeting progress overview for this series."""
    from app.services.summarizer import summarize_series

    s = db.get(MeetingSeries, series_id)
    if s is None:
        raise HTTPException(404, "Series not found")

    meetings = db.scalars(
        select(Meeting).where(Meeting.series_id == series_id).order_by(Meeting.started_at)
    ).all()
    if not meetings:
        raise HTTPException(400, "No meetings in this series.")

    # Build per-meeting content: use existing summary if available, else first
    # few utterances as a mini-transcript.
    meetings_data: list[dict] = []
    for m in meetings:
        content = m.summary or ""
        if not content:
            utts = db.scalars(
                select(Utterance)
                .where(Utterance.meeting_id == m.id)
                .order_by(Utterance.seq)
                .limit(10)
            ).all()
            content = "\n".join(f"[{u.speaker_label or 'speaker'}] {u.text}" for u in utts)
        meetings_data.append(
            {
                "title": m.title,
                "date": m.started_at.strftime("%Y-%m-%d") if m.started_at else "unknown",
                "summary_or_transcript": content,
            }
        )

    summary = await summarize_series(meetings_data)
    if summary is None:
        raise HTTPException(503, "Summary unavailable — is the translator endpoint enabled?")
    s.summary = summary
    db.commit()
    return {"series_id": series_id, "summary": summary, "meetings_analyzed": len(meetings_data)}
