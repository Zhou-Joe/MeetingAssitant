# MeetingAssistant — Implementation Plan

A self-hosted, real-time bilingual (EN↔ZH) meeting transcription web app with speaker voiceprint recognition and persistent meeting storage.

> Living document. Last updated: **Phase 5 complete — all features shipped, running on M4 Mac.**

---

## Status: ✅ Fully functional on M4 Mac (no GPU required)

The entire app — real ASR, real translation, diarization, voiceprint — runs locally on Apple Silicon. No NVIDIA server needed for daily use.

### What works end-to-end
- **Live recording** → mic → FSMN-VAD segmentation → SenseVoice ASR (RTF 0.06) → LM Studio translation (lfm2.5-2.6b-mlx) → bilingual transcript
- **Speaker diarization** → ERes2NetV2 embeddings → agglomerative clustering → speaker labels per utterance
- **Voiceprint enrollment** → upload audio → register named speakers → auto-relabel clusters to names
- **Meeting storage** → list / search / review / inline-edit / export (MD/TXT/SRT/JSON) / delete
- **Settings UI** → switch ASR backend (stub/SenseVoice-CPU/FunASR-WS), configure translator endpoint, test connection

---

## 1. Goals

1. **Real-time transcription** of meetings with open-source ASR ✅
2. **Real-time translation** between English and Chinese ✅
3. **Speaker recognition via voiceprint** ✅
4. **Persistent meeting storage** ✅

## 2. Final Decisions (revised from original plan)

| Decision | Final choice | What changed & why |
|---|---|---|
| ASR | **SenseVoice-Small** (not Paraformer-streaming) | Paraformer-online ID is dead (ModelScope 404). SenseVoice is faster (RTF 0.06), supports auto LID, handles code-switching |
| VAD | **FSMN-VAD standalone** (not bundled into SenseVoice) | Bundling FSMN-VAD as a SenseVoice `vad_model` BREAKS recognition (over-segments → mis-IDs as Japanese). Must run VAD separately, then feed clean segments to SenseVoice |
| Translation | **LM Studio** (lfm2.5-2.6b-mlx) on Apple Silicon | Originally planned vLLM, but vLLM doesn't support MPS. LM Studio serves the same OpenAI-compatible API and runs locally. ⚠️ 2.6B model truncates long mixed text — consider qwen2.5-7b for better quality |
| Speaker embeddings | **ERes2NetV2** (not CAM++/3D-Speaker) | 3D-Speaker has no clean Python API (CLI scripts only). funasr's registered ERes2NetV2 (iic/speech_eres2netv2_sv_zh-cn_16k-common) is newer, more accurate, 192-dim |
| Diarization | Energy segmentation → cluster → align | Pragmatic; sklearn agglomerative clustering on cosine embeddings. Not pyannote-grade but works for 2-5 person meetings |
| Deploy | No Docker, single venv | Originally planned 3 venvs, but everything (ASR + translator client + diarizer) runs in one Python process. LM Studio is a separate process (its own app) |

## 3. Tech Stack

| Layer | Model (ModelScope ID) | Runtime | Port |
|---|---|---|---|
| **ASR** | `iic/SenseVoiceSmall` | funasr in-process (CPU, RTF 0.06) | — |
| **VAD** | `iic/speech_fsmn_vad_zh-cn-16k-common-pytorch` | funasr in-process (standalone, segments before ASR) | — |
| **Translation** | `lfm2.5-2.6b-mlx` (LM Studio) or any OpenAI-compatible endpoint | LM Studio (separate app) | 1234 |
| **Speaker embeddings** | `iic/speech_eres2netv2_sv_zh-cn_16k-common` | funasr in-process (192-dim) | — |
| **Backend** | — | FastAPI + WebSocket + SQLAlchemy | 7860 |
| **DB** | — | SQLite | — |
| **Frontend** | — | React + Vite + TypeScript + Tailwind | 5173 (dev) |

## 4. Architecture

```
Browser (React, port 5173 dev / 80 prod)
  │ mic → Web Audio API → 16kHz PCM → WebSocket frames
  ▼
FastAPI Gateway (port 7860)
  ├─▶ FunASR WS server (port 10095) ──2pass──▶ streaming transcript
  │                                            │
  │                                            ▼ (on utterance finalize)
  │                                       vLLM Qwen2.5 (port 8000)
  │                                            │
  │                                       EN↔ZH translation
  │                                            │
  └─◀── live bilingual transcript + speaker ───┘
  │
  ├─▶ SQLite / Postgres (utterances, meetings, speakers, voiceprints)
  └─▶ audio file storage (for post-processing)

Post-meeting async job:
  full audio → 3D-Speaker CAM++ diarize → cluster embeddings
                                              │
              voiceprint DB ◀──── cosine-match enrolled speakers
                                              │
              relabel "Speaker 3" → "Alice" in transcript
```

### Three Python environments (prod)

| venv | Service | Why separate |
|---|---|---|
| `venv-funasr` | FunASR WS server (ASR) | torch + funasr + modelscope deps |
| `venv-vllm` | vLLM server (translation) | torch + vLLM, may need different torch/CUDA version |
| `venv-app` | FastAPI gateway + 3D-Speaker | torch + fastapi + sqlalchemy + 3D-Speaker |

Managed via systemd units in prod (see `deploy/`).

## 5. Project Structure

```
MeetingAssistant/
├── PLAN.md                    # This document
├── README.md                  # Setup + run instructions
├── backend/                   # FastAPI app (venv-app)
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py            # FastAPI app, mounts REST + WS routers
│   │   ├── config.py          # env-based config (ASR/vLLM URLs, DB path)
│   │   ├── db.py              # SQLAlchemy engine + session
│   │   ├── models.py          # Meeting, Utterance, Speaker, Voiceprint
│   │   ├── routers/
│   │   │   ├── meetings.py    # REST: list/get/create/update/delete meetings
│   │   │   ├── speakers.py    # REST: list speakers, enroll voiceprint
│   │   │   └── stream.py      # WebSocket: live audio in, transcript out
│   │   ├── services/
│   │   │   ├── asr_client.py  # connect to FunASR WS, parse 2-pass output
│   │   │   ├── translator.py  # call vLLM (OpenAI SDK) for EN↔ZH per utterance
│   │   │   ├── diarizer.py    # post-meeting: 3D-Speaker on full audio
│   │   │   └── voiceprint.py  # enroll + cosine-match against DB
│   │   └── jobs/
│   │       └── post_meeting.py# async: diarize → match voiceprints → relabel
│   └── alembic/               # DB migrations
├── frontend/                  # React app
│   ├── package.json
│   ├── src/
│   │   ├── App.tsx
│   │   ├── pages/
│   │   │   ├── MeetingList.tsx   # home: past meetings, search, start new
│   │   │   ├── LiveSession.tsx   # live transcription (mic → WS → bilingual)
│   │   │   └── MeetingDetail.tsx # past meeting: transcript, edit, export
│   │   ├── components/
│   │   │   ├── TranscriptPane.tsx
│   │   │   ├── TranslationPane.tsx
│   │   │   ├── SpeakerBadge.tsx
│   │   │   ├── MicControls.tsx
│   │   │   └── VoiceprintEnroll.tsx
│   │   ├── hooks/
│   │   │   ├── useAudioCapture.ts  # Web Audio API → 16kHz PCM → WS frames
│   │   │   └── useLiveTranscript.ts
│   │   ├── lib/api.ts             # REST client (fetch wrapper)
│   │   └── styles/                # Tailwind + design tokens
│   └── tailwind.config.js
└── deploy/
    ├── funasr/               # venv setup + start script for ASR
    ├── vllm/                 # venv setup + start script for translation
    └── nginx.conf            # (prod) reverse-proxy frontend + backend
```

## 6. Data Model

- **Meeting**: `id, title, started_at, ended_at, status (live/processing/done), audio_path, summary`
- **Utterance**: `id, meeting_id, seq, start_ts, end_ts, text, lang, translation, speaker_label, is_final`
- **Speaker**: `id, name, color, created_at`
- **Voiceprint**: `id, speaker_id, embedding (blob), sample_path`

## 7. Phased Roadmap (all complete)

### Phase 0 — Scaffold ✅
PLAN.md, README.md, backend (FastAPI) + frontend (Vite) scaffolds booting and proxying.

### Phase 1 — Streaming transcription core ✅
WebSocket `/ws/stream` (audio → ASR → translate → persist → bilingual JSON out), useAudioCapture/useLiveTranscript hooks, LiveSession page. Stub ASR + stub translator.

### Phase 2 — Meeting storage & history ✅
MeetingDetail (full transcript, inline edit, search-in-meeting, export MD/TXT/SRT/JSON, delete), MeetingList with title search.

### Visual identity ✅
Bilingual "tape deck" workbench (frontend-design skill). Warm-dark palette (ink/carbon/bone/ash/ember/jade), Fraunces + Inter + Noto Sans SC + JetBrains Mono. Signature: live bilingual transcript with language-colored rules.

### Settings + LM Studio + real ASR ✅
Settings UI (DB-persisted, live-switchable). Translator → LM Studio (lfm2.5-2.6b-mlx). ASR → SenseVoice on CPU.

### Phase 3+4 — Diarization + voiceprint ✅
ERes2NetV2 embeddings, energy segmentation + cosine clustering, voiceprint enrollment + auto-relabel. Speakers page, "Identify speakers" button.

### Phase 5 — Polish ✅
- FSMN-VAD standalone segmentation (fixes continuous-speech no-pause issue)
- Speaker dropdown in EditableEntry (manual reassign)
- Cross-meeting search page
- Deploy scripts (start-backend.sh, start-frontend.sh, nginx.conf)

## 8. Deploy

See `deploy/`:
- `start-backend.sh` — venv setup + install + uvicorn (port 7860)
- `start-frontend.sh` — build + serve (port 5173)
- `nginx.conf` — reverse proxy (frontend + /api + /ws)

For the NVIDIA GPU host: switch ASR backend to "funasr" (WebSocket mode) in Settings, run FunASR's WS server separately, point translator at vLLM instead of LM Studio.

## 8. Frontend Design

Designed via the `frontend-design` skill's two-pass process (brainstorm → critique). The aesthetic risk goes into **the live bilingual transcript view** — the moment where two languages coexist in real time is the most characteristic thing in this app's world.

To be defined in detail when building Phases 1–2:
- 4–6 color tokens
- Characterful display face + readable body face (must handle CJK + Latin well)
- One signature element (the bilingual transcript layout)
- Avoid the skill's anti-patterns: no warm-cream serif, no acid-green-on-black, no newspaper columns

## 9. Key Risks (flagged for honesty)

- **Code-switching accuracy** — no model has an independently-audited SEAME MER. Phase 1 must include testing on *real* meeting audio before committing further.
- **FunASR weights license** — custom FunASR Model Open Source License v1.1 (NOT Apache-2.0), fine for personal/internal use but read it before any external use.
- **vLLM torch vs FunASR torch version conflict** — the main reason for 3 separate venvs; document compatible versions in README.
- **vLLM on Apple Silicon** — doesn't work well. Dev on Mac will use a stub/mock translator; real translation only on the NVIDIA box.

## 10. Model Benchmarks (verified, for reference)

| Model | Metric | Value | Source type |
|---|---|---|---|
| SenseVoice-Small | CER (Chinese) | 7.81% | vendor (FunASR README) |
| Paraformer-Large | CER (Chinese) | ~10% | vendor |
| Whisper-large-v3 | CER (Chinese) | ~20% | vendor comparison |
| Qwen3-ASR-1.7B | WER (English, avg) | ~5.76% | independent (HF Open ASR Leaderboard) |
| Qwen3-ASR (chunked/streaming) | WER degradation | 1.77× worse vs batch | independent (arXiv:2604.14493) |
| FireRedASR2 | CER (Chinese) | ~2.9% | vendor |

**Why FunASR over Qwen3-ASR for streaming**: FunASR's 2-pass is purpose-built and production-proven for real-time streaming; Qwen3-ASR is more accurate in batch but its "streaming" is pseudo-streaming (vLLM-only, no timestamps, measurable WER degradation). For real-time meetings, FunASR wins on deployment maturity.

## 11. Key References

- FunASR: https://github.com/modelscope/FunASR · streaming docs: https://www.funasr.com/blog/funasr-realtime-streaming-asr.html
- FunASR license: https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE
- 3D-Speaker: https://github.com/alibaba-damo-academy/3D-Speaker · CAM++: https://modelscope.cn/models/iic/speech_campplus_sv_zh-cn_3dspeaker_16k
- vLLM: https://github.com/vllm-project/vllm
- WhisperLiveKit (reference impl): https://github.com/QUENTINFUXA/WHISPERLIVEKIT
- Independent ASR deep-dive: https://ruoqijin.com/blog/asr-deep-dive-2025-2026
