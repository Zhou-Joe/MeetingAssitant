"""Speaker voiceprint — ERes2NetV2 embedding extraction + cosine matching.

ERes2NetV2 (iic/speech_eres2netv2_sv_zh-cn_16k-common) produces 192-dim speaker
embeddings. Two same-speaker clips have high cosine similarity (>0.7 typically);
different speakers score near 0. We use it for both:
  - enrollment: embed a known speaker's clip, store the vector
  - identification: embed each diarized cluster, match against enrolled vectors

Embeddings are stored as float32 bytes in the Voiceprint.embedding column.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from app.db import SessionLocal
from app.models import Speaker, Voiceprint

logger = logging.getLogger(__name__)

# Cosine similarity above this → same speaker. ERes2NetV2 same-speaker scores
# are typically 0.8+; different speakers <0.3. 0.5 is a safe middle ground.
MATCH_THRESHOLD = 0.5

_EmbedModel = None  # cached AutoModel singleton (heavy to load)


def _get_embed_model():
    global _EmbedModel
    if _EmbedModel is None:
        from funasr import AutoModel

        logger.info("loading ERes2NetV2 speaker embedding model…")
        from app.gpu import pick_device

        _EmbedModel = AutoModel(
            model="iic/speech_eres2netv2_sv_zh-cn_16k-common",
            disable_update=True,
            device=pick_device(),
        )
        logger.info("ERes2NetV2 loaded.")
    return _EmbedModel


def extract_embedding(samples: np.ndarray) -> np.ndarray:
    """Extract a 192-dim embedding from a float32 16kHz mono array.

    Returns a flat (192,) float32 vector.
    """
    model = _get_embed_model()
    res = model.generate(input=samples, cache={})
    emb = np.asarray(res[0]["spk_embedding"]).flatten()
    return emb.astype(np.float32)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity of two embedding vectors, in [-1, 1]."""
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


# ---------------------------------------------------------------------------
# Enrollment + matching against the DB.
# ---------------------------------------------------------------------------


def enroll_speaker(speaker_id: int, samples: np.ndarray, sample_path: Optional[str] = None) -> None:
    """Compute and store an embedding for an existing Speaker."""
    emb = extract_embedding(samples)
    db = SessionLocal()
    try:
        vp = Voiceprint(
            speaker_id=speaker_id,
            embedding=emb.tobytes(),
            sample_path=sample_path,
        )
        db.add(vp)
        db.commit()
    finally:
        db.close()


def list_enrolled() -> list[tuple[int, str, str, np.ndarray]]:
    """Return all enrolled voiceprints: (voiceprint_id, speaker_name, speaker_color, embedding)."""
    db = SessionLocal()
    try:
        rows = db.query(Voiceprint, Speaker).join(Speaker, Voiceprint.speaker_id == Speaker.id).all()
        return [
            (vp.id, spk.name, spk.color, np.frombuffer(vp.embedding, dtype=np.float32))
            for vp, spk in rows
        ]
    finally:
        db.close()


def identify(embedding: np.ndarray) -> Optional[tuple[int, str, str, float]]:
    """Match an embedding against enrolled voiceprints.

    Returns (speaker_id, speaker_name, speaker_color, score) of the best match
    above MATCH_THRESHOLD, or None if no enrolled speaker is close enough.
    """
    enrolled = list_enrolled()
    if not enrolled:
        return None
    best: Optional[tuple[int, str, str, float]] = None
    for _vp_id, name, color, emb in enrolled:
        score = cosine_similarity(embedding, emb)
        if best is None or score > best[3]:
            best = (0, name, color, score)  # speaker_id filled by caller if needed
    if best and best[3] >= MATCH_THRESHOLD:
        # Look up the speaker_id for the best-matching name.
        db = SessionLocal()
        try:
            spk = db.query(Speaker).filter(Speaker.name == best[1]).first()
            if spk:
                return (spk.id, best[1], best[2], best[3])
        finally:
            db.close()
    return None
