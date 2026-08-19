<div align="center">

# MeetingAssistant

**Self-hosted, real-time bilingual (EN ↔ 中文) meeting transcription with speaker voiceprint recognition.**

Record a meeting — get a live bilingual transcript with identified speakers, AI summaries, and exportable notes. All running on your own machine, powered entirely by open-source models from ModelScope.

</div>

<p align="center">
  <img src="docs/images/hero-dashboard.png" alt="MeetingAssistant dashboard — meeting archive" width="900">
</p>

---

## ✨ Features

### Real-time transcription
- **Live bilingual ASR** — English and Chinese transcribed as you speak, with automatic language detection (supports `zh`, `en`, `mixed`)
- **Simultaneous audio sources** — capture your microphone *and* system/tab audio at the same time, mixed into one stream
- **Stepped VAD** — adaptive silence detection: lenient (1.0s) for natural speech, aggressive (0.6s) for long monologues, so text always appears promptly
- **Last-utterance flush** — no more waiting until "Stop" to see the final sentence; an inactivity timeout flushes the buffer automatically

<p align="center">
  <img src="docs/images/live-session.png" alt="Live recording session with bilingual transcript" width="900">
</p>

### Real-time translation
- **Toggle on/off per session** — the 译 ON/OFF switch skips LLM calls entirely when off, not just hiding the UI
- **Non-blocking** — transcript text appears instantly; translation arrives as a follow-up message so the LLM never stalls the live feed
- **Any OpenAI-compatible endpoint** — works with [LM Studio](https://lmstudio.ai), [vLLM](https://github.com/vllm-project/vllm), Ollama, or a hosted API

### Speaker voiceprint recognition
- **Automatic diarization** — segment → embed → cluster to identify *who spoke when*
- **Voiceprint enrollment** — register a speaker's voice from an uploaded clip *or* directly from a meeting's audio with one click
- **Auto-naming** — once enrolled, future meetings automatically label that voice with the assigned name via cosine-similarity matching
- **Click-to-rename** — fix any speaker label inline; the change propagates across the meeting

<p align="center">
  <img src="docs/images/speaker-detail.png" alt="Meeting detail with speaker diarization and editable transcript" width="900">
</p>

### Meeting series & cross-meeting insights
- **Group recurring meetings** — create a series (e.g. "Weekly Standup") and assign meetings to it
- **Series-level AI overview** — generates a progress report across all meetings in a series: ✅ Achieved · 🔄 In Progress · ⏭ What's Next · 📌 Key Decisions
- **Persistent summaries** — every summary is stored in the database until you regenerate it

### Export
- **HTML** — self-contained styled transcript page with color-coded speakers, timestamped turns, and the AI summary
- **Markdown** — grouped by speaker, with translations as blockquotes
- **TXT** · **SRT subtitles** · **JSON**

<p align="center">
  <img src="docs/images/html-export.png" alt="HTML export — styled transcript with speaker color coding" width="750">
</p>

### Everything else
- **Resume recording** — continue an existing meeting, utterance numbering picks up where it left off
- **Reprocess** — re-run VAD + transcription + diarization on the full audio for cleaner segment boundaries than the live incremental pass
- **Full-text search** — search across all meetings (text + translation), with highlighted matches and deep links
- **Runtime settings** — switch ASR backends, translator endpoints, and models from the UI — no restart needed
- **Graceful degradation** — stub ASR + stub translator modes let the full app run on a GPU-less machine for development

---

## 🏗 Architecture

<p align="center">
  <img src="docs/images/architecture.png" alt="System architecture diagram" width="820">
</p>

| Layer | Technology |
|---|---|
| **Frontend** | React 18 · TypeScript · Vite 5 · Tailwind CSS 3 |
| **Backend** | FastAPI · SQLAlchemy 2.0 · SQLite · WebSocket |
| **ASR** | [SenseVoice-Small](https://modelscope.cn/models/iic/SenseVoiceSmall) (`iic/SenseVoiceSmall`) — non-autoregressive, auto language ID |
| **VAD** | [FSMN-VAD](https://modelscope.cn/models/iic/speech_fsmn_vad_zh-cn-16k-common-pytorch) — run standalone (not bundled with SenseVoice) |
| **Speaker ID** | [ERes2NetV2](https://modelscope.cn/models/iic/speech_eres2netv2_sv_zh-cn_16k-common) — 192-dim embeddings, cosine matching |
| **Translation / Summary** | Any OpenAI-compatible LLM (LM Studio, vLLM, etc.) |

> **All models are from [ModelScope](https://modelscope.cn).** No proprietary APIs required.

---

## 📋 Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| **Python** | 3.11 or 3.12 | ML inference runs on CPU (M4 Mac mini verified) |
| **Node.js** | 20+ | Frontend dev server |
| **npm** | 10+ | Comes with Node |
| **LLM endpoint** | optional | LM Studio / vLLM for translation & summaries. Without it, stubs are used. |
| **GPU** | not required | SenseVoice RTF ≈ 0.06 on CPU. A GPU speeds up diarization but isn't needed. |

---

## 🚀 Installation & Setup

> 🪟 **Windows 部署**（uv + 国内镜像 + NVIDIA GPU）：见 [docs/DEPLOY-WINDOWS.md](docs/DEPLOY-WINDOWS.md)

### 1. Clone

```bash
git clone <your-repo-url> MeetingAssistant
cd MeetingAssistant
```

### 2. Backend setup

```bash
cd backend

# Create virtual environment
python3.12 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e .

# Install ML dependencies (FunASR, ModelScope, speaker diarization)
pip install funasr modelscope torchaudio scikit-learn librosa pydub onnxruntime

# Start the server
uvicorn app.main:app --reload --port 7860
```

> **🇨🇳 In China?** pip may hang on the default PyPI mirror. Use Aliyun:
> ```bash
> pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/
> ```
> Or create `backend/.venv/pip.conf`:
> ```ini
> [global]
> index-url = https://mirrors.aliyun.com/pypi/simple/
> ```

On first launch, models download automatically from ModelScope (~1.5 GB total) and the SQLite database is created.

### 3. Frontend setup

```bash
cd frontend

npm install
npm run dev
```

The dev server runs at **http://localhost:5173** and proxies `/api` and `/ws` to the backend on `:7860`.

### 4. (Optional) Configure the LLM

If you have [LM Studio](https://lmstudio.ai) running a model locally:

1. Start LM Studio's local server (default: `http://localhost:1234/v1`)
2. Open **Settings** in the app (`/settings`)
3. Set:
   - **Endpoint URL** → `http://localhost:1234/v1`
   - **Model** → your loaded model name
   - **Enabled** → On
4. Click **Test connection**

Without an LLM, the app uses stub translators. ASR and diarization work fully without any LLM.

---

## 📖 Usage Guide

### Record a meeting

1. Go to **Live** (`/live`)
2. Enter a session title
3. Toggle audio sources — 🎙 **Mic**, 🖥 **Tab/System**, or both
4. Click **Start**
5. Speak — the transcript streams in live, with translation appearing beneath each line
6. Toggle **译 ON/OFF** to enable/disable translation mid-session
7. Click **Stop** when done

The meeting is saved automatically with its audio for later review, reprocessing, and diarization.

### Identify speakers

After recording (or on any meeting's detail page):

1. Click **👥 Identify speakers** — runs diarization on the saved audio
2. Speakers appear as `speaker_0`, `speaker_1`, etc. in the transcript
3. **Click a speaker name** to rename them (e.g. `speaker_0` → `Alice`)
4. Click **🔊 register** next to a speaker to enroll their voiceprint from this meeting's audio
5. Future meetings will automatically label that voice with the name

### Create a meeting series

1. Go to **Series** (`/series`)
2. Click **New series** — give it a title (e.g. "Weekly Standup")
3. On any meeting's detail page, use the **Add to series** dropdown to assign it
4. Once a series has 2+ meetings, click **Summarize → Series overview** for a cross-meeting progress report

### Export

On any meeting detail page, click **Export** and choose:

| Format | Best for |
|---|---|
| **HTML** | Sharing a polished, styled transcript (color-coded speakers) |
| **Markdown** | Pasting into a wiki, Notion, or notes app |
| **TXT** | Quick plain-text copy |
| **SRT** | Subtitles for the audio/video recording |
| **JSON** | Re-import or programmatic processing |

---

## ⚙️ Configuration

### Environment variables (`.env`)

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./meetings.db` | Database connection string |
| `ASR_BACKEND` | `stub` | `stub` · `funasr_cpu` · `funasr` |
| `FUNASR_WS_URL` | `ws://localhost:10095` | FunASR WebSocket server (for `funasr` mode) |
| `TRANSLATOR_BASE_URL` | `http://192.168.1.16:1234/v1` | LLM endpoint (OpenAI-compatible) |
| `TRANSLATOR_MODEL` | `lfm2.5-2.6b-mlx` | Model name served by the endpoint |
| `TRANSLATOR_API_KEY` | `not-needed` | API key (LM Studio ignores this) |
| `TRANSLATOR_ENABLED` | `true` | Whether to call the LLM for translation |
| `AUDIO_STORAGE_PATH` | `./audio` | Where meeting WAV files are saved |

### ASR backends

| Backend | When to use | Models |
|---|---|---|
| `funasr_cpu` | **Recommended for local dev** — real transcription on CPU | SenseVoice-Small + FSMN-VAD |
| `funasr` | GPU server with FunASR WebSocket server running | Paraformer / SenseVoice via WS |
| `stub` | UI development without ML deps | Fake canned transcript |

All three are switchable from the **Settings** page at runtime — no restart needed.

### Runtime settings (Settings UI)

The Settings page (`/settings`) lets you change these without editing files or restarting:

- **ASR backend** — `stub` / `funasr_cpu` / `funasr`
- **FunASR WebSocket URL**
- **Translator endpoint URL**
- **Translator model name**
- **Translator API key**
- **Translator enabled** toggle
- **Test connection** button — probes the endpoint with a sample translation

---

## 🗄 Database schema

```
meetings          meeting_series      utterances
├── id            ├── id              ├── id
├── title         ├── title           ├── meeting_id (FK)
├── started_at    ├── description     ├── seq
├── ended_at      ├── summary         ├── start_ts / end_ts
├── status        ├── created_at      ├── text
├── audio_path                        ├── lang (en/zh/mixed)
├── summary                           ├── translation
├── series_id(FK)                     ├── speaker_label
└── ...                               └── is_final

speakers          voiceprints         settings
├── id            ├── id              ├── key (PK)
├── name          ├── speaker_id(FK)  ├── value (JSON)
├── color         ├── embedding       └── updated_at
└── created_at    ├── sample_path
                  └── created_at
```

---

## 🎨 Design

The UI follows a warm-dark **"tape deck / interpreter booth"** aesthetic:

| Token | Hex | Usage |
|---|---|---|
| `ink` | `#171614` | Page background |
| `carbon` | `#26241F` | Cards / surfaces |
| `bone` | `#E8E4DA` | Primary text |
| `ash` | `#8B8579` | Secondary text / labels |
| `ember` | `#E89B4C` | Primary accent (REC indicator, actions) |
| `jade` | `#6FAE8A` | Translation / success |

**Typography:** [Fraunces](https://fonts.google.com/specimen/Fraunces) (display serif) · [Inter](https://fonts.google.com/specimen/Inter) + [Noto Sans SC](https://fonts.google.com/specimen/Noto+Sans+SC) (sans, bilingual parity) · [JetBrains Mono](https://www.jetbrains.com/lp/mono/) (timestamps, labels)

---

## 📁 Project structure

```
MeetingAssistant/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app + lifespan
│   │   ├── config.py            # Static settings (env-driven)
│   │   ├── runtime.py           # DB-backed runtime settings
│   │   ├── models.py            # SQLAlchemy models
│   │   ├── db.py                # Session + engine
│   │   ├── routers/
│   │   │   ├── meetings.py      # CRUD + diarize + reprocess + summarize
│   │   │   ├── stream.py        # WebSocket live session
│   │   │   ├── series.py        # Meeting series CRUD + overview
│   │   │   ├── speakers.py      # Speaker + voiceprint management
│   │   │   └── settings.py      # Runtime settings API
│   │   └── services/
│   │       ├── asr_client.py    # Stub / FunASR-WS / FunASR-CPU
│   │       ├── translator.py    # OpenAI-compatible translation
│   │       ├── summarizer.py    # Single + series summaries
│   │       ├── diarizer.py      # Energy seg → embed → cluster
│   │       ├── voiceprint.py    # ERes2NetV2 embedding + matching
│   │       ├── enroll.py        # Voiceprint enrollment
│   │       └── reprocess.py     # Full-audio re-transcription
│   ├── audio/                   # Saved meeting WAVs
│   ├── meetings.db              # SQLite database
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── pages/               # MeetingList, LiveSession, MeetingDetail,
│   │   │                        # Series, Speakers, Search, Settings
│   │   ├── components/          # TranscriptEntry, EditableEntry
│   │   ├── hooks/               # useAudioCapture, useLiveTranscript
│   │   ├── lib/                 # api.ts, export.ts
│   │   └── styles/              # Tailwind + design tokens
│   ├── tailwind.config.js
│   └── package.json
├── deploy/                      # start scripts + nginx config
└── docs/                        # README images
```

---

## 🔧 Production deployment

For a single-host deployment behind nginx:

```bash
# Backend
cd backend
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 7860

# Frontend (build + serve)
cd frontend
npm run build
npx serve dist -l 5173

# Or use the included nginx config
cp deploy/nginx.conf /etc/nginx/sites-available/meetingassistant
# Edit upstream ports as needed, then enable
```

The included `deploy/nginx.conf` serves the built frontend, falls back to `index.html` for SPA routing, and proxies `/api/` and `/ws/` (with WebSocket upgrade) to the backend.

---

## 🧠 Model details

| Task | Model | ModelScope ID | RTF (CPU) |
|---|---|---|---|
| **Speech recognition** | SenseVoice-Small | `iic/SenseVoiceSmall` | ~0.06 |
| **Voice activity detection** | FSMN-VAD | `iic/speech_fsmn_vad_zh-cn-16k-common-pytorch` | — |
| **Speaker embedding** | ERes2NetV2 | `iic/speech_eres2netv2_sv_zh-cn_16k-common` | ~0.02 |

**Why SenseVoice over Paraformer?** SenseVoice-Small is non-autoregressive — it transcribes a full utterance in a single forward pass, making it fast on CPU. It also has built-in automatic language identification (zh/en/ja/ko/yue) and handles code-switching (mid-sentence language mixing) well.

**Why FSMN-VAD standalone?** Bundling VAD as SenseVoice's `vad_model` caused over-segmentation and language mis-identification in testing. Running FSMN-VAD separately and feeding clean segments to SenseVoice produces far better results.

---

## 📝 License

This project uses open-source models from [ModelScope](https://modelscope.cn). Check each model's license for usage terms:

- SenseVoice-Small: Apache 2.0
- FSMN-VAD: Apache 2.0
- ERes2NetV2: Apache 2.0

---

<div align="center">

**Built for bilingual meetings. Self-hosted, private, yours.**

</div>
