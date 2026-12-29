#!/usr/bin/env sh
# setup.sh - One-time setup on macOS / Linux: private venv in ~/.cache/explainer-video/venv
set -e
ROOT="${EXPLAINER_VIDEO_HOME:-$HOME/.cache/explainer-video}"
VENV="$ROOT/venv"
mkdir -p "$ROOT"
if [ ! -x "$VENV/bin/python" ]; then
  for p in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$p" >/dev/null 2>&1; then "$p" -m venv "$VENV"; break; fi
  done
fi
"$VENV/bin/python" -m pip install --upgrade pip --quiet
"$VENV/bin/python" -m pip install -r "$(dirname "$0")/requirements.txt" --quiet
echo "OK. Python for videos: $VENV/bin/python"
