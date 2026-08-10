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
    has_cjk = any(ch in _CJK for ch in text)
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

    Buffers incoming PCM, uses FSMN-VAD to find utterance boundaries, and
    transcribes each closed segment with SenseVoice-Small (auto language ID).
    Heavy on first use (~10-30s model load, ~1GB RAM); fast after that.

    Note: no partials — final per VAD segment. The trade-off: no live-typing
    flicker, but a few hundred ms latency until VAD closes a segment.
    """

    name = "funasr_cpu"

    # VAD silence threshold: emit a segment after this much trailing silence.
    _VAD_SILENCE_SEC = 0.8
    # Max segment length before forcing a flush (avoids unbounded buffer).
    _MAX_SEGMENT_SEC = 20.0
    # Minimum segment length before we consider flushing (avoid tiny clips).
    _MIN_SEGMENT_SEC = 1.0
    # RMS below this on the trailing window counts as silence.
    _SILENCE_RMS = 0.008

    def __init__(self) -> None:
        AutoModel = _load_funasr_automodel()
        if AutoModel is None or AutoModel is False:
            raise RuntimeError(
                "funasr package required for CPU ASR. Install with: "
                "pip install funasr modelscope torch torchaudio"
            )
        # Load lazily on first feed, not at construction — keeps app startup
        # fast and lets the user fix install issues without breaking boot.
        self._model = None
        self._sessions: dict[str, _FunasrCpuSession] = {}

    def _ensure_model(self):
        if self._model is None:
            logger.info("loading SenseVoice-Small from ModelScope…")
            from funasr import AutoModel  # type: ignore

            # SenseVoice-Small alone — it's end-to-end (handles its own
            # punctuation + language ID). Empirically, adding an external
            # FSMN-VAD here breaks recognition (VAD over-segments and SenseVoice
            # mis-IDs tiny fragments as Japanese). We do our own energy-based
            # segmentation in feed() to decide when to call generate().
            self._model = AutoModel(
                model="iic/SenseVoiceSmall",
                disable_update=True,
            )
            logger.info("SenseVoice-Small loaded.")
        return self._model

    async def start_session(self) -> str:
        sid = f"cpufunasr-{int(time.time() * 1000)}"
        self._sessions[sid] = _FunasrCpuSession()
        return sid

    async def feed(self, session_id: str, audio: bytes) -> AsyncIterator[AsrResult]:
        session = self._sessions.get(session_id)
        if session is None or session.finished:
            return

        # Append new int16 samples to the session buffer.
        import struct

        new_samples = struct.unpack(f"<{len(audio)//2}h", audio)
        session.buffer.extend(new_samples)

        import numpy as np

        n = len(session.buffer)
        buffered_sec = n / 16000.0

        # Don't flush until we have at least the minimum segment length.
        if buffered_sec < self._MIN_SEGMENT_SEC:
            return

        # Decide whether to flush: trailing silence, or max length.
        silence_samples = int(self._VAD_SILENCE_SEC * 16000)
        should_flush = False
        if buffered_sec >= self._MAX_SEGMENT_SEC:
            should_flush = True
        elif n > silence_samples:
            tail = np.asarray(session.buffer[-silence_samples:], dtype=np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(tail ** 2)))
            if rms < self._SILENCE_RMS:
                should_flush = True

        if not should_flush:
            return

        # Flush: transcribe the buffered segment, then clear the buffer.
        samples = np.asarray(session.buffer, dtype=np.float32) / 32768.0
        yield await self._transcribe_and_emit(session, samples, is_final=False)

    async def _transcribe_and_emit(
        self, session: "_FunasrCpuSession", samples: "np.ndarray", is_final: bool
    ) -> AsrResult:
        """Run SenseVoice on a segment in a worker thread, return one AsrResult."""

        def _infer():
            model = self._ensure_model()
            return model.generate(
                input=samples,
                cache=session.cache,
                language="auto",
                use_itn=True,
            )

        try:
            result = await asyncio.to_thread(_infer)
        except Exception as e:
            logger.warning("SenseVoice inference error: %s", e)
            # Clear the buffer so we don't loop on a bad segment.
            session.buffer.clear()
            return AsrResult(text="", is_final=True, lang="unknown")

        # Reset the buffer once consumed.
        session.buffer.clear()

        text = ""
        if result:
            raw = result[0].get("text") or ""
            text = _clean_sensevoice_text(raw)

        if not text:
            return AsrResult(text="", is_final=True, lang="unknown")

        elapsed = time.monotonic() - session.start_time
        return AsrResult(
            text=text,
            is_final=True,
            lang=_detect_lang(text),
            start_ts=max(0.0, elapsed - len(samples) / 16000.0),
            end_ts=elapsed,
        )

    async def end_session(self, session_id: str) -> AsyncIterator[AsrResult]:
        session = self._sessions.get(session_id)
        if session is None:
            return
        session.finished = True
        # Flush any remaining buffered audio as a final segment.
        import numpy as np

        if len(session.buffer) > 1600 * 0.3:  # > ~0.3s leftover
            samples = np.asarray(session.buffer, dtype=np.float32) / 32768.0
            yield await self._transcribe_and_emit(session, samples, is_final=True)
        return
        yield  # async generator (matches protocol)

    async def close(self) -> None:
        self._sessions.clear()


@dataclass
class _FunasrCpuSession:
    start_time: float = field(default_factory=time.monotonic)
    buffer: list = field(default_factory=list)  # int16 samples
    cache: dict = field(default_factory=dict)  # funasr streaming state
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
