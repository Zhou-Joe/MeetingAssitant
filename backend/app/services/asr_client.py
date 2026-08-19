"""ASR client — abstraction over FunASR's WebSocket streaming server.

In production this connects to FunASR's `funasr-wss-server` (2-pass: online
streaming partials + offline refinement). On the Mac dev machine (no GPU) we
run a StubAsrClient that generates fake partial/final messages so the full
frontend+backend pipeline can be developed and tested.

Both clients implement the same protocol: call `start_session()` to get a
session id, feed audio bytes via `feed()`, and receive ASR results through the
async iterator / callback interface. The FastAPI stream router wires whichever
client is configured.

FunASR 2-pass message format (what the real client parses):
    {
        "mode": "2pass",
        "text": "你好 hello",
        "is_final": false,        # True for offline-refined final
        "timestamp": {"start": 1234, "end": 5678}  # ms, optional
    }

We emit the same shape from the stub so the frontend is identical either way.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import AsyncIterator, Literal, Optional, Protocol

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class AsrResult:
    """One ASR emission — partial or final."""

    text: str
    is_final: bool
    lang: str = "unknown"  # en | zh | mixed | unknown
    start_ts: Optional[float] = None  # seconds from session start
    end_ts: Optional[float] = None


class AsrClient(Protocol):
    """Interface both the stub and the real FunASR client implement."""

    async def start_session(self) -> str:
        """Begin a streaming session; return a session id."""
        ...

    async def feed(self, session_id: str, audio: bytes) -> AsyncIterator[AsrResult]:
        """Feed a chunk of 16kHz mono PCM; yield any results triggered."""
        ...

    async def flush_pending(self, session_id: str) -> AsyncIterator[AsrResult]:
        """Force-emit buffered audio when no new chunks arrive (inactivity)."""
        ...

    async def end_session(self, session_id: str) -> AsyncIterator[AsrResult]:
        """Flush remaining results when the client stops the session."""
        ...

    async def close(self) -> None:
        """Release any held resources (connection pools, etc.)."""
        ...


# ---------------------------------------------------------------------------
# Stub client — generates fake EN/ZH transcript on a timer. Mac dev only.
# ---------------------------------------------------------------------------

# A canned bilingual "meeting" the stub cycles through, so the UI has realistic
# content to render (partial updates, finals, language switches).
_STUB_SCRIPT: list[tuple[str, str]] = [
    ("zh", "大家好，我们开始今天的会议"),
    ("en", "Let's get started with the quarterly review"),
    ("zh", "首先看一下上季度的营收数据"),
    ("en", "Revenue is up fifteen percent year over year"),
    ("zh", "这个增长主要来自海外市场"),
    ("en", "Any questions before we move on?"),
    ("zh", "好的，那我们继续讨论下半年的计划"),
]


@dataclass
class _StubSession:
    start_time: float = field(default_factory=time.monotonic)
    chunk_count: int = 0
    finished: bool = False
    # buffered text for the current utterance, emitted word-by-word as partials
    current_words: list[str] = field(default_factory=list)
    word_idx: int = 0
    utterance_idx: int = 0


class StubAsrClient:
    """Fake ASR for local development. Produces believable partial→final flow.

    Emits one word per ~0.6s of fed audio (approximated by chunk count), builds
    up a partial, then marks the utterance final. Cycles through `_STUB_SCRIPT`.
    When real FunASR is wired in (`funasr_enabled=True`), this class is unused.
    """

    name = "stub"

    def __init__(self) -> None:
        self._sessions: dict[str, _StubSession] = {}

    async def start_session(self) -> str:
        sid = f"stub-{int(time.time() * 1000)}"
        self._sessions[sid] = _StubSession()
        return sid

    async def feed(self, session_id: str, audio: bytes) -> AsyncIterator[AsrResult]:
        session = self._sessions.get(session_id)
        if session is None or session.finished:
            return
        # Approximate: every chunk advances the script by one word.
        # Real audio size is ignored — this is purely for driving the UI.
        session.chunk_count += 1
        lang, full_text = _STUB_SCRIPT[session.utterance_idx % len(_STUB_SCRIPT)]
        words = full_text.split()
        if session.word_idx < len(words):
            session.current_words = words[: session.word_idx + 1]
            session.word_idx += 1
            elapsed = time.monotonic() - session.start_time
            yield AsrResult(
                text=" ".join(session.current_words),
                is_final=False,
                lang=lang,
                start_ts=elapsed,
                end_ts=elapsed,
            )
        else:
            # utterance complete
            elapsed = time.monotonic() - session.start_time
            yield AsrResult(
                text=full_text,
                is_final=True,
                lang=lang,
                start_ts=max(0.0, elapsed - 1.5),
                end_ts=elapsed,
            )
            session.current_words = []
            session.word_idx = 0
            session.utterance_idx += 1

    async def flush_pending(self, session_id: str) -> AsyncIterator[AsrResult]:
        return
        yield  # stub emits immediately; nothing buffered to flush

    async def end_session(self, session_id: str) -> AsyncIterator[AsrResult]:
        session = self._sessions.get(session_id)
        if session is not None:
            session.finished = True
        return
        yield  # makes this an async generator (matches the AsrClient protocol)

    async def close(self) -> None:
        self._sessions.clear()


# ---------------------------------------------------------------------------
# Real FunASR client — connects to funasr-wss-server. Used on the GPU host.
#
# The FunASR WS protocol (v2) expects a JSON config frame first, then binary
# audio chunks. It returns JSON frames with {mode, text, is_final, ...}.
# Implementation is intentionally a thin async wrapper; robust reconnection
# and backpressure can be added once we've validated against a real server.
# ---------------------------------------------------------------------------

try:  # websockets is a backend dep; import lazily so the stub path is portable
    import websockets  # type: ignore
    from websockets.exceptions import ConnectionClosed  # type: ignore
except Exception:  # pragma: no cover — optional in stub-only dev
    websockets = None  # type: ignore
    ConnectionClosed = Exception  # type: ignore


class FunasrAsrClient:
    """Real FunASR streaming client. Used when settings.funasr_enabled is True."""

    name = "funasr"

    def __init__(self, ws_url: str = settings.funasr_ws_url) -> None:
        if websockets is None:  # pragma: no cover
            raise RuntimeError(
                "websockets package required for FunasrAsrClient. "
                "Run: pip install websockets"
            )
        self._ws_url = ws_url
        self._conns: dict[str, "websockets.WebSocketClientProtocol"] = {}

    async def start_session(self) -> str:
        sid = f"funasr-{int(time.time() * 1000)}"
        conn = await websockets.connect(self._ws_url)
        # FunASR handshake: send config as first text frame.
        config = {
            "mode": "2pass",
            "chunk_size": [5, 10, 5],  # 600ms chunk (FunASR convention)
            "wav_name": sid,
            "wav_format": "pcm",
            "is_speaking": True,
            "hotwords": "",
            "itn": True,
        }
        await conn.send(json.dumps(config))
        self._conns[sid] = conn
        return sid

    async def feed(self, session_id: str, audio: bytes) -> AsyncIterator[AsrResult]:
        conn = self._conns.get(session_id)
        if conn is None:
            return
        await conn.send(audio)
        # Drain any results FunASR has queued. Non-blocking: read while available.
        while True:
            try:
                raw = await asyncio.wait_for(conn.recv(), timeout=0.05)
            except asyncio.TimeoutError:
                return
            except ConnectionClosed:
                return
            payload = json.loads(raw)
            text = payload.get("text", "").strip()
            if not text:
                continue
            # FunASR uses "mode" to distinguish online-partial vs offline-final.
            is_final = payload.get("is_final", False) or payload.get("mode") == "offline"
            ts = payload.get("timestamp") or {}
            yield AsrResult(
                text=text,
                is_final=is_final,
                lang=_detect_lang(text),
                start_ts=(ts.get("start", 0) or 0) / 1000.0,
                end_ts=(ts.get("end", 0) or 0) / 1000.0,
            )

    async def flush_pending(self, session_id: str) -> AsyncIterator[AsrResult]:
        # FunASR WS server flushes on its own cadence; nothing extra to do here.
        # (The CPU client is the one that buffers and needs explicit flushing.)
        return
        yield

    async def end_session(self, session_id: str) -> AsyncIterator[AsrResult]:
        conn = self._conns.get(session_id)
        if conn is None:
            return
        # Tell FunASR the speaker is done; it flushes its final offline pass.
        try:
            await conn.send(json.dumps({"is_speaking": False}))
        except ConnectionClosed:
            return
        # Drain remaining messages until the server closes or goes quiet.
        while True:
            try:
                raw = await asyncio.wait_for(conn.recv(), timeout=1.0)
            except (asyncio.TimeoutError, ConnectionClosed):
                break
            payload = json.loads(raw)
            text = payload.get("text", "").strip()
            if not text:
                continue
            ts = payload.get("timestamp") or {}
            yield AsrResult(
                text=text,
                is_final=True,
                lang=_detect_lang(text),
                start_ts=(ts.get("start", 0) or 0) / 1000.0,
                end_ts=(ts.get("end", 0) or 0) / 1000.0,
            )
        await conn.close()
        self._conns.pop(session_id, None)

    async def close(self) -> None:
        for conn in list(self._conns.values()):
            try:
                await conn.close()
            except Exception:
                pass
        self._conns.clear()


# ---------------------------------------------------------------------------
# Language detection — heuristic, good enough to route translation.
# ---------------------------------------------------------------------------

_CJK = set(range(0x4E00, 0x9FFF + 1)) | set(range(0x3400, 0x4DBF + 1))


def _detect_lang(text: str) -> Literal["en", "zh", "mixed", "unknown"]:
    if not text:
        return "unknown"
    has_cjk = any(ord(ch) in _CJK for ch in text)
    has_latin = any(ch.isalpha() and ch.isascii() for ch in text)
    if has_cjk and has_latin:
        return "mixed"
    if has_cjk:
        return "zh"
    if has_latin:
        return "en"
    return "unknown"


# ---------------------------------------------------------------------------
# CPU-local FunASR client — loads SenseVoice-Small in-process via the funasr
# Python lib. SenseVoice is non-autoregressive, so it's fast even on CPU
# (RTF ~0.06 on M4), supports auto language ID (zh/en/ja/ko/yue), and
# handles code-switching well. Validated empirically: 8.2s bilingual clip
# transcribed in 0.53s with correct zh+en.
#
# Strategy: SenseVoice is non-streaming (whole-utterance), so we buffer PCM
# and use FSMN-VAD to detect speech-segment boundaries. Each closed segment
# is transcribed as a final utterance. No partials (cleaner UI than the
# stub's word-by-word flicker). On session end, any remaining buffered audio
# is flushed as a final segment.
# ---------------------------------------------------------------------------

_FunasrAutoModel = None  # lazily imported


def _load_funasr_automodel():
    """Import funasr's AutoModel once."""
    global _FunasrAutoModel
    if _FunasrAutoModel is not False:
        try:
            from funasr import AutoModel  # type: ignore

            _FunasrAutoModel = AutoModel
        except Exception as e:  # pragma: no cover — funasr optional
            logger.warning("funasr not available (%s); CPU ASR disabled", e)
            _FunasrAutoModel = False
    return _FunasrAutoModel


# SenseVoice output is prefixed with tags like <|zh|><|NEUTRAL|><|Speech|><|withitn|>
# Strip them before returning the clean transcript.
import re as _re

_TAG_RE = _re.compile(r"<\|[^|]*\|>")


def _clean_sensevoice_text(text: str) -> str:
    return _TAG_RE.sub("", text).strip()


class FunasrCpuClient:
    """In-process SenseVoice ASR on CPU. For real local transcription.

    Two-model pipeline:
      1. FSMN-VAD finds speech-segment boundaries (handles natural pauses
         AND continuous speech with background noise — energy-based VAD can't).
      2. SenseVoice-Small transcribes each segment (auto language ID,
         punctuation, code-switching).

    The VAD runs on the growing buffer every ~2s of new audio. Each VAD run
    returns closed segments; we transcribe all-but-the-last (the last is still
    growing) and emit them as finals. On session end, the final open segment
    is flushed too.
    """

    name = "funasr_cpu"

    # Run VAD after this much new audio arrives.
    _VAD_CHECK_SEC = 2.0
    # Stepped VAD cutoff. The first tier uses a longer silence tolerance so
    # natural pauses inside a normal-length utterance don't split it. Once the
    # current (still-growing) segment exceeds this length, the tolerance drops
    # to the second tier so a long monologue flushes sooner rather than
    # being held until Stop.
    _VAD_TIER1_SEC = 20.0
    _VAD_TIER1_SILENCE_MS = 1000   # lenient — natural conversational breaks
    _VAD_TIER2_SILENCE_MS = 600    # aggressive — long monologue, flush on shorter pause
    _VAD_TIER2_SEC = 30.0          # hard cap: if still one segment past this, force-flush

    def __init__(self) -> None:
        AutoModel = _load_funasr_automodel()
        if AutoModel is None or AutoModel is False:
            raise RuntimeError(
                "funasr package required for CPU ASR. Install with: "
                "pip install funasr modelscope torch torchaudio"
            )
        self._vad = None
        self._asr = None
        self._sessions: dict[str, _FunasrCpuSession] = {}

    def _ensure_models(self):
        if self._asr is None:
            from funasr import AutoModel  # type: ignore

            from app.gpu import pick_device

            device = pick_device()
            logger.info("loading FSMN-VAD + SenseVoice-Small from ModelScope (device=%s)…", device)
            self._vad = AutoModel(
                model="iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
                disable_update=True,
                device=device,
            )
            self._asr = AutoModel(
                model="iic/SenseVoiceSmall",
                disable_update=True,
                device=device,
            )
            logger.info("VAD + SenseVoice loaded.")
        return self._vad, self._asr

    async def start_session(self) -> str:
        sid = f"cpufunasr-{int(time.time() * 1000)}"
        self._sessions[sid] = _FunasrCpuSession()
        return sid

    async def feed(self, session_id: str, audio: bytes) -> AsyncIterator[AsrResult]:
        session = self._sessions.get(session_id)
        if session is None or session.finished:
            return

        import struct

        new_samples = struct.unpack(f"<{len(audio)//2}h", audio)
        session.buffer.extend(new_samples)
        session.unprocessed += len(new_samples)

        # Only run VAD periodically (it's not free).
        if session.unprocessed < self._VAD_CHECK_SEC * 16000:
            return
        session.unprocessed = 0

        # Run VAD on the full buffer; collect closed segments to transcribe.
        import numpy as np

        samples = np.asarray(session.buffer, dtype=np.float32) / 32768.0
        # Stepped VAD: pick the silence tolerance based on how long the
        # current (still-growing) segment is. Short segment → lenient
        # (don't split on a natural breath). Long segment → aggressive
        # (flush on the next short pause so it's not held forever).
        silence_ms = self._VAD_TIER1_SILENCE_MS
        vad_segments = await self._run_vad(samples, silence_ms=silence_ms)

        # If VAD produced segments, the last one is still growing. If it's
        # already past the tier-1 threshold, re-run with the aggressive
        # silence tolerance so a long monologue closes sooner.
        force_flush_tail = False
        if vad_segments:
            last_start_ms, _ = vad_segments[-1]
            cur_len_sec = (len(session.buffer) / 16000) - (last_start_ms / 1000.0)
            if cur_len_sec > self._VAD_TIER1_SEC:
                silence_ms = self._VAD_TIER2_SILENCE_MS
                vad_segments = await self._run_vad(samples, silence_ms=silence_ms)
                # After the aggressive re-run, if the tail segment is STILL the
                # only one and has grown past the tier-2 hard cap (speaker just
                # won't stop), force-flush it so the user sees *something* live
                # instead of waiting until Stop.
                if len(vad_segments) == 1:
                    last_start_ms2, _ = vad_segments[-1]
                    cur_len_sec2 = (len(session.buffer) / 16000) - (last_start_ms2 / 1000.0)
                    if cur_len_sec2 > self._VAD_TIER2_SEC:
                        force_flush_tail = True

        if not vad_segments:
            return

        # Is the last segment still growing, or has the VAD already closed it?
        # FSMN-VAD closes a segment once `max_end_silence_time` of trailing
        # silence has passed — the segment's end_ms then sits well before the
        # end of the buffer. If the gap between the segment end and the buffer
        # end has reached the silence tolerance, the segment is FINAL (the
        # speaker stopped) and must be emitted now. Only a tail that ends at
        # the buffer's edge is genuinely still growing.
        # Without this, the last sentence of a meeting never shows live: audio
        # frames keep arriving (mic silence is still frames), so no inactivity
        # timeout ever fires, and the closed segment sits in the buffer until
        # someone speaks again or the user hits Stop.
        buffer_end_ms = len(session.buffer) / 16000.0 * 1000.0
        tail_end_ms = vad_segments[-1][1]
        tail_closed = (buffer_end_ms - tail_end_ms) >= silence_ms

        # Decide which segments to emit:
        #   - All segments except the last are "closed" (silence detected after).
        #   - The last segment is emitted too when either:
        #       a) tail_closed — VAD already closed it (speaker stopped), or
        #       b) force_flush_tail — it grew past the tier-2 hard cap with no
        #          pause at all, so we cut it so the user sees *something* live.
        to_emit: list[tuple[int, int]] = []
        if force_flush_tail or tail_closed:
            to_emit = list(vad_segments)
        elif len(vad_segments) > 1:
            to_emit = vad_segments[:-1]

        for start_ms, end_ms in to_emit:
            seg = self._slice(samples, start_ms, end_ms)
            if len(seg) < 1600:  # < 0.1s
                continue
            # Adjust to absolute session timestamps (buffer may have been trimmed).
            abs_start = start_ms + session.buffer_offset_ms
            abs_end = end_ms + session.buffer_offset_ms
            yield await self._transcribe(session, seg, abs_start, abs_end)

        # Trim already-emitted audio from the buffer so the next VAD run
        # doesn't re-segment and re-transcribe it.
        # - If we emitted all segments including the last (force-flush case),
        #   clear the buffer entirely — start fresh.
        # - Otherwise keep from the last (un-emitted) segment's start onward.
        if to_emit:
            last_emitted = to_emit[-1]
            if last_emitted == vad_segments[-1]:
                # We emitted everything (closed tail or force-flush). Advance
                # the absolute offset by the full buffer length before
                # clearing, or subsequent timestamps would restart at ~0.
                session.buffer_offset_ms += int(len(session.buffer) / 16000 * 1000)
                session.buffer.clear()
            else:
                keep_from_ms = vad_segments[-1][0]
                keep_from_sample = int(keep_from_ms / 1000 * 16000)
                if 0 < keep_from_sample < len(session.buffer):
                    session.buffer = session.buffer[keep_from_sample:]
                    session.buffer_offset_ms += keep_from_ms

    async def _run_vad(
        self,
        samples: "np.ndarray",
        silence_ms: int = _VAD_TIER1_SILENCE_MS,
    ) -> list[tuple[int, int]]:
        """Run FSMN-VAD, return list of (start_ms, end_ms).

        `silence_ms` controls `max_end_silence_time` — how many ms of silence
        closes a segment. Caller picks it per the stepped-VAD policy.
        """

        def _infer():
            vad, _ = self._ensure_models()
            res = vad.generate(
                input=samples,
                cache={},
                batch_size=1,
                threshold=0.85,               # higher = stricter speech detection
                max_end_silence_time=silence_ms,  # ms of silence to close a segment
                speech_to_sil_time=200,        # min speech before a close counts
            )
            return res[0].get("value", []) if res else []

        try:
            return await asyncio.to_thread(_infer)
        except Exception as e:
            logger.warning("VAD error: %s", e)
            return []

    def _slice(self, samples: "np.ndarray", start_ms: int, end_ms: int) -> "np.ndarray":
        s = int(start_ms / 1000 * 16000)
        e = int(end_ms / 1000 * 16000)
        return samples[s:e]

    async def _transcribe(
        self,
        session: "_FunasrCpuSession",
        seg_samples: "np.ndarray",
        start_ms: int,
        end_ms: int,
    ) -> AsrResult:
        def _infer():
            _, asr = self._ensure_models()
            return asr.generate(input=seg_samples, cache={}, language="auto", use_itn=True)

        try:
            result = await asyncio.to_thread(_infer)
        except Exception as e:
            logger.warning("SenseVoice inference error: %s", e)
            return AsrResult(text="", is_final=True, lang="unknown")

        text = ""
        if result:
            raw = result[0].get("text") or ""
            text = _clean_sensevoice_text(raw)

        return AsrResult(
            text=text,
            is_final=True,
            lang=_detect_lang(text),
            start_ts=start_ms / 1000.0,
            end_ts=end_ms / 1000.0,
        )

    async def flush_pending(self, session_id: str) -> AsyncIterator[AsrResult]:
        """Force-emit the currently-growing segment without waiting for VAD.

        Called when audio has stopped arriving (the speaker finished their last
        sentence and paused). Without this, the last utterance of any meeting
        is stuck in the buffer until either more audio closes it via VAD or the
        user hits Stop. This guarantees the user sees the last sentence live.

        Strategy: run VAD once on the current buffer. If it yields segments,
        emit ALL of them (including the tail) and clear the buffer — the tail
        is the unfinished sentence and we flush it as-is.
        """
        session = self._sessions.get(session_id)
        if session is None or session.finished:
            return
        if len(session.buffer) < 1600:  # < 0.1s — nothing to flush
            return

        import numpy as np

        samples = np.asarray(session.buffer, dtype=np.float32) / 32768.0
        vad_segments = await self._run_vad(samples)
        if not vad_segments:
            # VAD found no speech boundary — but we have ≥0.1s of audio. Flush
            # it as one segment anyway (edge case: very short trailing clip).
            vad_segments = [(0, int(len(session.buffer) / 16000 * 1000))]

        for start_ms, end_ms in vad_segments:
            seg = self._slice(samples, start_ms, end_ms)
            if len(seg) < 1600:
                continue
            abs_start = start_ms + session.buffer_offset_ms
            abs_end = end_ms + session.buffer_offset_ms
            yield await self._transcribe(session, seg, abs_start, abs_end)

        # We emitted everything — clear the buffer so it isn't re-flushed.
        session.buffer.clear()
        session.buffer_offset_ms += int(len(samples) / 16000 * 1000)

    async def end_session(self, session_id: str) -> AsyncIterator[AsrResult]:
        session = self._sessions.get(session_id)
        if session is None:
            return
        session.finished = True
        # Flush whatever remains in the (already-trimmed) buffer.
        import numpy as np

        samples = np.asarray(session.buffer, dtype=np.float32) / 32768.0
        if len(samples) > 1600:
            vad_segments = await self._run_vad(samples)
            for start_ms, end_ms in vad_segments:
                seg = self._slice(samples, start_ms, end_ms)
                if len(seg) < 1600:
                    continue
                abs_start = start_ms + session.buffer_offset_ms
                abs_end = end_ms + session.buffer_offset_ms
                yield await self._transcribe(session, seg, abs_start, abs_end)
        return
        yield  # async generator (matches protocol)

    async def close(self) -> None:
        self._sessions.clear()


@dataclass
class _FunasrCpuSession:
    start_time: float = field(default_factory=time.monotonic)
    buffer: list = field(default_factory=list)  # int16 samples
    unprocessed: int = 0
    # Absolute ms offset of buffer[0] from session start. Grows as we trim
    # already-transcribed audio from the front of the buffer.
    buffer_offset_ms: int = 0
    finished: bool = False


# ---------------------------------------------------------------------------
# Singleton accessor — the router uses whichever client is configured.
#
# `asr_backend` is read from runtime settings so the Settings UI can switch
# between stub / funasr / funasr_cpu without a restart. The choice is made
# per-session (each WS connection builds its own session via start_session),
# so we re-read the setting on every get_asr_client() call.
# ---------------------------------------------------------------------------

_client: Optional[AsrClient] = None
_client_backend: Optional[str] = None


def get_asr_client() -> AsrClient:
    """Return the configured ASR client.

    Backend is chosen from runtime setting `asr_backend`:
      - "stub"       : fake ASR (dev, no GPU)
      - "funasr"     : real FunASR via WS server (GPU host)
      - "funasr_cpu" : real FunASR loaded in-process on CPU (slow, local test)
    """
    global _client, _client_backend
    from app import runtime

    backend = runtime.get("asr_backend")
    # Rebuild if the backend changed since we last built the singleton.
    if _client is None or _client_backend != backend:
        if backend == "funasr":
            _client = FunasrAsrClient()
        elif backend == "funasr_cpu":
            _client = FunasrCpuClient()
        else:
            _client = StubAsrClient()
        _client_backend = backend
    return _client
