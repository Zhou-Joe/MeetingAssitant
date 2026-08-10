"""Meeting REST routes.

Phase 0: minimal CRUD to verify the scaffold. Full search/edit/export added in Phase 2.
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Meeting, Utterance

router = APIRouter(prefix="/api/meetings", tags=["meetings"])


class MeetingCreate(BaseModel):
    title: str


class MeetingOut(BaseModel):
    id: int
    title: str
    started_at: datetime
    ended_at: Optional[datetime]
    status: str

    model_config = {"from_attributes": True}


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
    for key in ("title", "ended_at", "status", "summary"):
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
