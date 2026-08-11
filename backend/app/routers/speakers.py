"""Speaker + voiceprint REST routes.

Create named speakers, enroll a voiceprint by uploading an audio clip, list
and delete. The enrollment computes an ERes2NetV2 embedding and stores it.
"""

import io
import logging
from typing import Optional

import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Speaker, Voiceprint

router = APIRouter(prefix="/api/speakers", tags=["speakers"])
logger = logging.getLogger(__name__)


class SpeakerCreate(BaseModel):
    name: str
    color: str = "#E89B4C"  # default ember


class SpeakerOut(BaseModel):
    id: int
    name: str
    color: str
    voiceprint_count: int = 0

    model_config = {"from_attributes": True}


@router.get("", response_model=list[SpeakerOut])
def list_speakers(db: Session = Depends(get_db)) -> list[dict]:
    speakers = db.scalars(select(Speaker).order_by(Speaker.name)).all()
    out: list[dict] = []
    for s in speakers:
        out.append(
            {
                "id": s.id,
                "name": s.name,
                "color": s.color,
                "voiceprint_count": len(s.voiceprints),
            }
        )
    return out


@router.post("", response_model=SpeakerOut, status_code=201)
def create_speaker(payload: SpeakerCreate, db: Session = Depends(get_db)) -> Speaker:
    speaker = Speaker(name=payload.name, color=payload.color)
    db.add(speaker)
    db.commit()
    db.refresh(speaker)
    return speaker


@router.delete("/{speaker_id}", status_code=204)
def delete_speaker(speaker_id: int, db: Session = Depends(get_db)) -> None:
    speaker = db.get(Speaker, speaker_id)
    if speaker is None:
        raise HTTPException(404, "Speaker not found")
    db.delete(speaker)
    db.commit()


@router.post("/{speaker_id}/enroll", response_model=SpeakerOut)
async def enroll_voiceprint(
    speaker_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> Speaker:
    """Upload an audio clip to enroll this speaker's voiceprint.

    Accepts any format librosa can read (wav/mp3/aiff/flac). Computes an
    ERes2NetV2 embedding and stores it.
    """
    import librosa

    speaker = db.get(Speaker, speaker_id)
    if speaker is None:
        raise HTTPException(404, "Speaker not found")

    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Empty audio file.")

    try:
        samples, _ = librosa.load(io.BytesIO(raw), sr=16000, mono=True)
    except Exception as e:
        raise HTTPException(400, f"Could not read audio: {e}")

    samples = samples.astype(np.float32)
    if len(samples) < 16000 * 0.3:
        raise HTTPException(400, "Audio too short (need at least 0.3s).")

    from app.services.voiceprint import extract_embedding

    try:
        emb = extract_embedding(samples)
    except Exception as e:
        raise HTTPException(500, f"Embedding extraction failed: {e}")

    vp = Voiceprint(
        speaker_id=speaker_id,
        embedding=emb.tobytes(),
        sample_path=None,
    )
    db.add(vp)
    db.commit()
    db.refresh(speaker)
    return {
        "id": speaker.id,
        "name": speaker.name,
        "color": speaker.color,
        "voiceprint_count": len(speaker.voiceprints),
    }


@router.post("/enroll-from-meeting/{meeting_id}")
def enroll_from_meeting(
    meeting_id: int,
    speaker_label: str,
    speaker_name: str = "",
    color: str = "#E89B4C",
) -> dict:
    """Enroll a voiceprint by extracting a speaker's audio from a meeting.

    Pulls all utterances tagged with `speaker_label` from the meeting's saved
    audio, concatenates them, and computes the embedding. Creates or reuses a
    Speaker named `speaker_name` (defaults to the label).

    After this, future meetings' diarization will auto-identify this person.
    """
    import asyncio

    from app.services.enroll import enroll_from_meeting as run_enroll

    try:
        result = run_enroll(meeting_id, speaker_label, speaker_name or None, color)
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))
