#!/bin/bash
# Start the MeetingAssistant backend, detached from any terminal.
#
# Usage:
#   ./deploy/start-backend.sh          # start (idempotent; skips if running)
#   ./deploy/start-backend.sh restart  # kill existing instance, start fresh
#
# The backend listens on :7860 (Vite dev proxy and nginx both point here).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$ROOT/backend/.venv"
PORT=7860
LOG=/tmp/meetingassistant-backend.log

if [[ "${1:-}" == "restart" ]]; then
  PID=$(lsof -ti :"$PORT" -sTCP:LISTEN 2>/dev/null || true)
  if [[ -n "$PID" ]]; then
    echo "stopping existing backend (pid $PID)…"
    kill "$PID" || true
    sleep 2
  fi
fi

if lsof -ti :"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "backend already running on :$PORT (log: $LOG)"
  exit 0
fi

if [[ ! -d "$VENV" ]]; then
  echo "venv missing at $VENV — creating…"
  python3.12 -m venv "$VENV"
  cat > "$VENV/pip.conf" <<'EOF'
[global]
index-url = https://mirrors.aliyun.com/pypi/simple/
trusted-host = mirrors.aliyun.com
EOF
  # shellcheck disable=SC1091
  source "$VENV/bin/activate"
  pip install -e "$ROOT/backend"
  pip install funasr modelscope torchaudio scikit-learn librosa pydub onnxruntime
else
  # shellcheck disable=SC1091
  source "$VENV/bin/activate"
fi

cd "$ROOT/backend"
export PYTHONUNBUFFERED=1
nohup uvicorn app.main:app --host 0.0.0.0 --port "$PORT" > "$LOG" 2>&1 &
disown

# Wait for readiness (max ~15s).
for _ in $(seq 1 30); do
  if curl -sf "http://localhost:$PORT/api/health" >/dev/null 2>&1; then
    echo "backend up on :$PORT (log: $LOG)"
    exit 0
  fi
  sleep 0.5
done

echo "backend failed to become healthy — check $LOG" >&2
exit 1
