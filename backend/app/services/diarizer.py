"""Speaker diarization — segment audio, cluster by voice, label utterances.

Pipeline:
  1. Load the meeting's saved audio (16kHz mono).
  2. Segment into ~2s windows with energy-based voice activity detection.
  3. Extract an ERes2NetV2 embedding for each speech segment.
  4. Cluster embeddings (agglomerative, cosine) into N speakers.
  5. For each utterance (by timestamp), find which cluster overlaps and assign
     the speaker label.
  6. If voiceprints are enrolled, match each cluster's centroid to a known
     speaker and relabel "speaker_0" → "Alice", etc.

This is a pragmatic diarizer — not as fancy as pyannote's, but runs locally
on CPU/MPS with no extra deps beyond funasr (already installed) + sklearn
(comes with the ML stack). Good enough for 2-5 person meetings.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np

from app.services import voiceprint

logger = logging.getLogger(__name__)

# Segmentation params
_FRAME_SEC = 2.0  # window length for embedding extraction
_HOP_SEC = 1.0  # hop between windows
_MIN_ENERGY = 0.005  # RMS below this = silence, skip
_SR = 16000

# Cluster count: try 2-6 speakers, pick by silhouette
_MIN_CLUSTERS = 2
_MAX_CLUSTERS = 6


@dataclass
class Segment:
    """A windowed slice of audio with a start time."""

    start: float  # seconds
    end: float  # seconds
    embedding: Optional[np.ndarray] = None
    cluster: int = -1


def _load_audio(path: str) -> np.ndarray:
    import librosa

    samples, _ = librosa.load(path, sr=_SR, mono=True)
    return samples.astype(np.float32)


def _segment_by_energy(samples: np.ndarray) -> list[Segment]:
    """Sliding-window segmentation; keep windows with voice energy."""
    frame = int(_FRAME_SEC * _SR)
    hop = int(_HOP_SEC * _SR)
    segments: list[Segment] = []
    for i in range(0, len(samples) - frame + 1, hop):
        window = samples[i : i + frame]
        rms = float(np.sqrt(np.mean(window ** 2)))
        if rms < _MIN_ENERGY:
            continue
        segments.append(Segment(start=i / _SR, end=(i + frame) / _SR))
    return segments


def _embed_segments(segments: list[Segment], samples: np.ndarray) -> None:
    """Fill in the embedding for each segment by running ERes2NetV2."""
    for seg in segments:
        start_idx = int(seg.start * _SR)
        end_idx = int(seg.end * _SR)
        seg_audio = samples[start_idx:end_idx]
        try:
            seg.embedding = voiceprint.extract_embedding(seg_audio)
        except Exception as e:
            logger.warning("embedding failed for segment %.1f-%.1fs: %s", seg.start, seg.end, e)


def _cluster(segments: list[Segment]) -> int:
    """Agglomerative clustering on embeddings. Returns number of clusters found."""
    from sklearn.cluster import AgglomerativeClustering
    from sklearn.metrics import silhouette_score

    embs = np.stack([s.embedding for s in segments if s.embedding is not None])
    if len(embs) < 2:
        for s in segments:
            s.cluster = 0
        return 1

    # Cosine distance = 1 - cosine similarity. AgglomerativeClustering supports
    # metric='cosine' with linkage='average'.
    best_n = _MIN_CLUSTERS
    best_score = -1.0
    # Try a range; pick by silhouette (or fall back to fixed if too few samples)
    max_possible = min(_MAX_CLUSTERS, len(embs))
    for n in range(_MIN_CLUSTERS, max_possible + 1):
        try:
            labels = AgglomerativeClustering(
                n_clusters=n, metric="cosine", linkage="average"
            ).fit_predict(embs)
            if len(set(labels)) < 2:
                continue
            score = silhouette_score(embs, labels, metric="cosine")
            if score > best_score:
                best_score = score
                best_n = n
        except Exception:
            continue

    final_labels = AgglomerativeClustering(
        n_clusters=best_n, metric="cosine", linkage="average"
    ).fit_predict(embs)
    idx = 0
    for s in segments:
        if s.embedding is not None:
            s.cluster = int(final_labels[idx])
            idx += 1
    return best_n


def _label_utterances(
    meeting_id: int, segments: list[Segment]
) -> dict[int, str]:
    """Assign a speaker label to each utterance by overlapping segment cluster.

    Returns {utterance_id: label}.
    """
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import Utterance

    db = SessionLocal()
    labels: dict[int, str] = {}
    try:
        utterances = db.scalars(
            select(Utterance).where(Utterance.meeting_id == meeting_id).order_by(Utterance.seq)
        ).all()
        for utt in utterances:
            utt_start = utt.start_ts or 0
            utt_end = utt.end_ts or utt_start
            # Find segments overlapping this utterance; majority vote.
            overlaps: dict[int, int] = {}
            for seg in segments:
                if seg.cluster < 0:
                    continue
                overlap = min(utt_end, seg.end) - max(utt_start, seg.start)
                if overlap > 0:
                    overlaps[seg.cluster] = overlaps.get(seg.cluster, 0) + int(overlap)
            if overlaps:
                best_cluster = max(overlaps, key=overlaps.get)
                labels[utt.id] = f"speaker_{best_cluster}"
    finally:
        db.close()
    return labels


def diarize_meeting(meeting_id: int, audio_path: str) -> dict[int, str]:
    """Full diarization pipeline. Returns {utterance_id: speaker_label}.

    Labels are "speaker_0", "speaker_1", etc. by cluster, then relabeled to
    known speaker names if voiceprints are enrolled.
    """
    logger.info("diarizing meeting %d from %s", meeting_id, audio_path)
    samples = _load_audio(audio_path)
    segments = _segment_by_energy(samples)
    if not segments:
        logger.warning("no speech segments found in %s", audio_path)
        return {}
    logger.info("found %d speech segments", len(segments))

    _embed_segments(segments, samples)
    n_clusters = _cluster(segments)
    logger.info("clustered into %d speakers", n_clusters)

    labels = _label_utterances(meeting_id, segments)

    # Relabel to known speakers if voiceprints are enrolled.
    enrolled = voiceprint.list_enrolled()
    if enrolled and labels:
        labels = _relabel_with_voiceprints(segments, labels, enrolled)

    # Persist labels to DB.
    _persist_labels(labels)
    return labels


def _relabel_with_voiceprints(
    segments: list[Segment],
    labels: dict[int, str],
    enrolled: list[tuple[int, str, str, np.ndarray]],
) -> dict[int, str]:
    """If we have enrolled speakers, map each cluster to the closest known voice.

    Computes each cluster's centroid embedding, matches it against enrolled
    voiceprints via cosine similarity, and rewrites "speaker_0" → "Alice".
    """
    # Build cluster → centroid
    by_cluster: dict[int, list[np.ndarray]] = {}
    for seg in segments:
        if seg.cluster >= 0 and seg.embedding is not None:
            by_cluster.setdefault(seg.cluster, []).append(seg.embedding)
    cluster_name: dict[int, str] = {}
    for cluster_id, embs in by_cluster.items():
        centroid = np.mean(embs, axis=0)
        match = voiceprint.identify(centroid)
        if match:
            _, name, _, _ = match
            cluster_name[cluster_id] = name
        else:
            cluster_name[cluster_id] = f"speaker_{cluster_id}"
    # Rewrite utterance labels
    return {
        uid: cluster_name.get(int(lbl.split("_")[1]) if lbl.startswith("speaker_") and lbl[8:].isdigit() else -1, lbl)
        for uid, lbl in labels.items()
    }


def _persist_labels(labels: dict[int, str]) -> None:
    from app.db import SessionLocal
    from app.models import Utterance

    db = SessionLocal()
    try:
        for uid, label in labels.items():
            utt = db.get(Utterance, uid)
            if utt is not None:
                utt.speaker_label = label
        db.commit()
    finally:
        db.close()
