# MeetingAssistant

Self-hosted, real-time bilingual (EN↔ZH) meeting transcription with speaker voiceprint recognition and persistent storage.

See [`PLAN.md`](./PLAN.md) for the full design and roadmap.

## Prerequisites

| Tool | Required version | Notes |
|---|---|---|
| **Python** | **3.11+** (system Python 3.9 is too old for FunASR/vLLM; this Mac has 3.12 via Homebrew) | `brew install python@3.12` or https://www.python.org/downloads/ |
| **Node.js** | 20+ | for the frontend |
| **NVIDIA GPU + CUDA** | for prod | dev on Mac uses stubs/mocks for ML inference |

Install Python 3.12 on macOS (if needed):
```bash
brew install python@3.12
```

**Use the Aliyun pip mirror** (default PyPI is very slow / unreliable from China). Each venv's `pip.conf` is preconfigured in this repo; for global use:
```bash
pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/
pip config set global.trusted-host mirrors.aliyun.com
```

## Quick start (dev, on Mac)

Only the app + frontend run locally with real ML services mocked. This is enough to develop the UI and backend logic.

### 1. Backend
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .   # uses aliyun mirror via .venv/pip.conf
uvicorn app.main:app --reload --port 7860
```
Server runs at http://localhost:7860. Hello-world health check at `GET /api/health`.

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
App runs at http://localhost:5173 (proxies API calls to the backend).

## Production setup (NVIDIA server)

Three Python venvs, each running one service. See `deploy/` for systemd units and start scripts.

### venv 1 — FunASR (streaming ASR, port 10095)
```bash
cd deploy/funasr
python3.12 -m venv .venv
source .venv/bin/activate
pip install funasr modelscope torch torchaudio
# start script TBD in Phase 1
```

Models (downloaded automatically from ModelScope on first use):
| Component | ModelScope ID |
|---|---|
| Paraformer streaming (online) | `iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-online` |
| Paraformer offline (refine) | `iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch` |
| VAD | `iic/speech_fsmn_vad_zh-cn-16k-common-pytorch` |
| Punctuation | `iic/punc_ct-transformer_cn-en-common-vocab471067-large` |

### venv 2 — vLLM (translation, port 8000)
```bash
cd deploy/vllm
python3.12 -m venv .venv
source .venv/bin/activate
pip install vllm
# start script TBD in Phase 1
```

Model: `Qwen/Qwen2.5-7B-Instruct` (from ModelScope).

### venv 3 — FastAPI app + 3D-Speaker (port 7860)
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .
# 3D-Speaker added in Phase 3
uvicorn app.main:app --host 0.0.0.0 --port 7860
```

Voiceprint model: `iic/speech_campplus_sv_zh-cn_3dspeaker_16k` (CAM++).

## Configuration

All runtime config is via environment variables (read in `backend/app/config.py`):

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./meetings.db` | DB connection |
| `FUNASR_WS_URL` | `ws://localhost:10095` | FunASR WebSocket server |
| `VLLM_BASE_URL` | `http://localhost:8000/v1` | vLLM OpenAI-compatible endpoint |
| `VLLM_MODEL` | `Qwen/Qwen2.5-7B-Instruct` | Translation model name |
| `AUDIO_STORAGE_PATH` | `./audio` | Where meeting audio is saved |

Copy `.env.example` to `.env` and adjust.

## Status

Phase 0 — scaffolding. See `PLAN.md` §7 for the full roadmap.
