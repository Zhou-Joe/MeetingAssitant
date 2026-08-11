"""Enroll a speaker's voiceprint from an existing meeting's audio.

Instead of requiring the user to upload a separate clean clip, this extracts
the audio segments belonging to a specific speaker label (from diarization)
and computes their embedding. That embedding is stored as a voiceprint, so
future meetings auto-identify this person.
"""

from __future__ import annotations

import logging

import numpy as np

from app.db import SessionLocal
from app.models import Meeting, Speaker, Utterance, Voiceprint

logger = logging.getLogger(__name__)
_SR = 16000


def enroll_from_meeting(
    meeting_id: int,
    speaker_label: str,
    speaker_name: str | None = None,
    color: str = "#E89B4C",
) -> dict:
    """Extract this speaker's audio from the meeting and enroll their voiceprint.

    1. Find all utterances with this speaker_label in the meeting.
    2. Load the meeting's audio, slice out those utterance time ranges.
    3. Concatenate the slices into one clip.
    4. Compute ERes2NetV2 embedding, store under a Speaker (create or reuse).
    """
    import librosa

    from app.services.voiceprint import extract_embedding

    db = SessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None or not meeting.audio_path:
            raise ValueError("Meeting or audio not found")

        utterances = db.scalars(
            db.query(Utterance)
            .filter(Utterance.meeting_id == meeting_id, Utterance.speaker_label == speaker_label)
            .order_by(Utterance.seq)
        ).all() if False else db.query(Utterance).filter(
            Utterance.meeting_id == meeting_id,
            Utterance.speaker_label == speaker_label,
        ).order_by(Utterance.seq).all()

        if not utterances:
            raise ValueError(f"No utterances found for speaker '{speaker_label}'")

        # Load audio
        audio, _ = librosa.load(meeting.audio_path, sr=_SR, mono=True)

        # Extract segments and concatenate
        slices: list[np.ndarray] = []
        for utt in utterances:
            s = int((utt.start_ts or 0) / 1000 * _SR) if (utt.start_ts or 0) > 100 else int((utt.start_ts or 0) * _SR)
            e = int((utt.end_ts or 0) / 1000 * _SR) if (utt.end_ts or 0) > 100 else int((utt.end_ts or 0) * _SR)
            # start_ts/end_ts are in seconds (not ms) — fix the check
            s = int((utt.start_ts or 0) * _SR)
            e = int((utt.end_ts or 0) * _SR)
            e = min(e, len(audio))
            if e - s >= _SR * 0.3:  # at least 0.3s
                slices.append(audio[s:e].astype(np.float32))

        if not slices:
            raise ValueError("No audio segments long enough for this speaker")

        combined = np.concatenate(slices)
        logger.info(
            "enroll: extracted %.1fs for '%s' from %d utterances",
            len(combined) / _SR, speaker_label, len(slices),
        )

        # Compute embedding
        emb = extract_embedding(combined)

        # Create or reuse Speaker
        name = speaker_name or speaker_label
        spk = db.query(Speaker).filter(Speaker.name == name).first()
        if spk is None:
            spk = Speaker(name=name, color=color)
            db.add(spk)
            db.commit()
            db.refresh(spk)

        # Store voiceprint
        vp = Voiceprint(
            speaker_id=spk.id,
            embedding=emb.tobytes(),
            sample_path=f"{meeting.audio_path}#{speaker_label}",
        )
        db.add(vp)
        db.commit()

        return {
            "speaker_id": spk.id,
            "speaker_name": spk.name,
            "audio_seconds": round(len(combined) / _SR, 1),
            "segments_used": len(slices),
        }
    finally:
        db.close()
