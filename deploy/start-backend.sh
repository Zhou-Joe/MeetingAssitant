#!/usr/bin/env bash
# Start the FastAPI backend (app + ASR + diarization in one process).
# Run from the project root on the host.
set -euo pipefail

cd "$(dirname "$0")/../backend"

# Create venv on first run.
if [ ! -d ".venv" ]; then
  python3.12 -m venv .venv
  # Configure aliyun mirror for speed in China.
  cat > .venv/pip.conf <<'EOF'
[global]
index-url = https://mirrors.aliyun.com/pypi/simple/
trusted-host = mirrors.aliyun.com
EOF
fi

source .venv/bin/activate
pip install -e .  # uses .venv/pip.conf mirror
pip install funasr modelscope addict datasets pydub onnxruntime Pillow simplejson sortedcontainers scikit-learn

export PYTHONUNBUFFERED=1
exec uvicorn app.main:app --host 0.0.0.0 --port 7860
