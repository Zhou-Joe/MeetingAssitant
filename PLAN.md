# MeetingAssistant — Implementation Plan

A self-hosted, real-time bilingual (EN↔ZH) meeting transcription web app with speaker voiceprint recognition and persistent meeting storage.

> Living document — update as the project evolves. Last updated: Phase 0.

---

## 1. Goals

1. **Real-time transcription** of meetings with open-source ASR (streaming, low-latency).
2. **Real-time translation** between English and Chinese (cascade: ASR → LLM translation).
3. **Speaker recognition via voiceprint** — enroll known speakers, auto-attribute utterances (post-meeting processing).
4. **Persistent meeting storage** — list, search, review, edit, and export past meetings.

## 2. Constraints & Decisions (confirmed)

| Decision | Choice | Rationale |
|---|---|---|
| Use case | Personal/internal tool | No commercial license restrictions; no auth needed |
| Dev environment | M4 Mac mini (this machine) | UI dev + backend logic; ML inference mocked or stubbed locally |
| Deploy target | NVIDIA GPU server (Linux) | Real ASR / translation / diarization inference |
| Auth | None (single-user) | Simplest; meetings are personal |
| Frontend | React + Vite + TypeScript + Tailwind | Modern, fast HMR, fits the `frontend-design` skill |
| Backend | Single FastAPI app | WebSocket (live audio) + REST (meetings) in one process |
| ASR model source | ModelScope only | All `iic/*` and `Qwen/*` namespace models |
| Deployment style | No Docker — 3 separate Python venvs | Each ML service isolated by dependency; managed via systemd in prod |
| Translation runtime | vLLM (NOT LM Studio) | LM Studio can't do Qwen3-ASR streaming or run FunASR/3D-Speaker (not LLMs) |

## 3. Tech Stack

| Layer | Model (ModelScope ID) | Runtime | Port |
|---|---|---|---|
| **Streaming ASR** | `iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-online` (2-pass online) + `iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch` (offline refine) | FunASR WS server | 10095 |
| **VAD** | `iic/speech_fsmn_vad_zh-cn-16k-common-pytorch` | bundled in FunASR pipeline | — |
| **Punctuation** | `iic/punc_ct-transformer_cn-en-common-vocab471067-large` | bundled in FunASR pipeline | — |
| **Translation** | `Qwen/Qwen2.5-7B-Instruct` (or 14B) | vLLM OpenAI-compatible server | 8000 |
| **Voiceprint / diarization** | `iic/speech_campplus_sv_zh-cn_3dspeaker_16k` (CAM++) | Python lib, imported in FastAPI | — |
| **Backend** | — | FastAPI + WebSocket + SQLAlchemy/Alembic | 7860 |
| **DB** | — | SQLite (dev) → Postgres (prod) | — |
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

## 7. Phased Roadmap

### Phase 0 — Spike & scaffold ✅ (current)
1. Write `PLAN.md` and `README.md` with the full model ID list, venv setup, and run commands.
2. Scaffold `backend/` (FastAPI) and `frontend/` (Vite) with hello-world endpoints.
3. Confirm both dev servers boot and talk to each other on the Mac.

### Phase 1 — Streaming transcription core
4. **Backend**: WebSocket endpoint `/ws/stream` — receives 16kHz PCM chunks, forwards to FunASR WS, parses 2-pass JSON, emits `{text, lang, is_final}` to client.
5. **Backend**: On each finalized utterance, call vLLM for translation → persist to DB.
6. **Frontend**: `useAudioCapture` hook (Web Audio API → resample to 16kHz → PCM frames), `useLiveTranscript` hook (WS message handling).
7. **Frontend**: `LiveSession` page — live bilingual transcript (original + translation).

### Phase 2 — Meeting storage & history
8. REST: meetings CRUD, utterance list/edit.
9. `MeetingList` page (home) — past meetings, search by title/text, start new.
10. `MeetingDetail` page — full transcript with timestamps, edit, export.

### Phase 3 — Speaker diarization (post-meeting)
11. `post_meeting` async job: load saved audio → 3D-Speaker diarize → align to utterance timestamps → assign `speaker_label`.
12. UI: speaker labels appear on utterances after processing; color-coded.

### Phase 4 — Voiceprint enrollment
13. `VoiceprintEnroll` UI — record/upload a clip → compute CAM++ embedding → store under a named Speaker.
14. Enhance post-meeting job: cosine-match diarized clusters against enrolled voiceprints → relabel `Speaker 3` → `Alice`.

### Phase 5 — Polish
15. Edit transcript inline, re-assign speakers via dropdown.
16. Search across all meetings.
17. Export (TXT/MD/SRT/JSON).
18. Prod deploy guide: 3 systemd units + nginx reverse proxy on the NVIDIA box.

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
