"""Reprocess a meeting's full audio — global re-segmentation + re-transcription.

During live recording, VAD runs incrementally on a growing buffer, which can
produce suboptimal segment boundaries. Reprocessing runs VAD on the *complete*
audio file in one pass, giving cleaner segment boundaries and more accurate
timestamps. Then it re-transcribes each segment with SenseVoice and replaces
the meeting's utterances with the improved set.

Optionally also re-runs diarization on the new segments, and translates them.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

import numpy as np

from app.db import SessionLocal
from app.models import Meeting, Utterance

logger = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<\|[^|]*\|>")
_SR = 16000


@dataclass
class ReprocessResult:
    meeting_id: int
    segments_found: int
    utterances_created: int
    speakers_found: list[str]


def reprocess_meeting(
    meeting_id: int,
    do_diarize: bool = True,
    do_translate: bool = False,
) -> ReprocessResult:
    """Full re-processing pipeline on saved audio.

    1. Load audio → global VAD → re-segment
    2. Transcribe each segment with SenseVoice
    3. Delete old utterances, insert new ones
    4. (optional) Re-diarize → assign speaker labels
    5. (optional) Translate new utterances
    """
    from app.services.asr_client import _clean_sensevoice_text, _detect_lang
    from app.services.diarizer import diarize_meeting
    from funasr import AutoModel

    db = SessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None:
            raise ValueError(f"meeting {meeting_id} not found")
        if not meeting.audio_path:
            raise ValueError("no audio saved for this meeting")
        audio_path = meeting.audio_path
    finally:
        db.close()

    # ── 1. Load audio ──
    import librosa

    samples, _ = librosa.load(audio_path, sr=_SR, mono=True)
    samples = samples.astype(np.float32)
    logger.info("reprocess: loaded %.1fs from %s", len(samples) / _SR, audio_path)

    # ── 2. Global VAD segmentation ──
    logger.info("reprocess: loading FSMN-VAD…")
    from app.gpu import pick_device

    device = pick_device()
    vad_model = AutoModel(
        model="iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
        disable_update=True,
        device=device,
    )
    vad_res = vad_model.generate(
        input=samples,
        cache={},
        batch_size=1,
        threshold=0.7,            # lower than live (0.85) — global view tolerates more sensitivity
        max_end_silence_time=600,  # 0.6s pause closes a segment
        speech_to_sil_time=200,
    )
    vad_segments: list[tuple[int, int]] = vad_res[0].get("value", []) if vad_res else []
    logger.info("reprocess: VAD found %d segments", len(vad_segments))

    # ── 3. Transcribe each segment with SenseVoice ──
    logger.info("reprocess: loading SenseVoice…")
    asr_model = AutoModel(model="iic/SenseVoiceSmall", disable_update=True, device=device)

    new_utterances: list[dict] = []
    for i, (start_ms, end_ms) in enumerate(vad_segments):
        s_idx = int(start_ms / 1000 * _SR)
        e_idx = int(end_ms / 1000 * _SR)
        seg = samples[s_idx:e_idx]
        if len(seg) < _SR * 0.3:  # < 0.3s skip
            continue
        res = asr_model.generate(input=seg, cache={}, language="auto", use_itn=True)
        raw = res[0].get("text", "") if res else ""
        text = _clean_sensevoice_text(raw)
        if not text:
            continue
        new_utterances.append({
            "seq": len(new_utterances) + 1,
            "start_ts": start_ms / 1000.0,
            "end_ts": end_ms / 1000.0,
            "text": text,
            "lang": _detect_lang(text),
        })
    logger.info("reprocess: transcribed %d utterances", len(new_utterances))

    # ── 4. Replace utterances in DB ──
    db = SessionLocal()
    try:
        # Delete old utterances
        db.query(Utterance).filter(Utterance.meeting_id == meeting_id).delete()
        # Insert new ones
        for u in new_utterances:
            db.add(Utterance(
                meeting_id=meeting_id,
                seq=u["seq"],
                start_ts=u["start_ts"],
                end_ts=u["end_ts"],
                text=u["text"],
                lang=u["lang"],
                translation=None,
                speaker_label=None,
                is_final=True,
            ))
        db.commit()
    finally:
        db.close()

    speakers_found: list[str] = []

    # ── 5. Re-diarize ──
    if do_diarize:
        logger.info("reprocess: running diarization…")
        try:
            diarize_meeting(meeting_id, audio_path)
            db = SessionLocal()
            try:
                rows = db.query(Utterance.speaker_label).filter(
                    Utterance.meeting_id == meeting_id,
                    Utterance.speaker_label.isnot(None),
                ).distinct().all()
                speakers_found = sorted({r[0] for r in rows if r[0]})
            finally:
                db.close()
        except Exception as e:
            logger.warning("reprocess: diarization failed: %s", e)

    # ── 6. Translate (optional, async caller handles this) ──
    # Translation is handled separately by the caller if do_translate is True,
    # since it needs the LLM endpoint and may be slow.

    return ReprocessResult(
        meeting_id=meeting_id,
        segments_found=len(vad_segments),
        utterances_created=len(new_utterances),
        speakers_found=speakers_found,
    )
