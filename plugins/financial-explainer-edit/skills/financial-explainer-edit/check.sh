#!/usr/bin/env bash
D="$(cd "$(dirname "$0")" && pwd)"
command -v ffmpeg >/dev/null 2>&1 || { echo "MISSING: ffmpeg"; exit 1; }
command -v node >/dev/null 2>&1 || { echo "MISSING: node"; exit 1; }
python3 "$D/scripts/plan/plan.py" --help >/dev/null 2>&1 || { echo "MISSING: python venv (numpy/Pillow)"; exit 1; }
echo "OK"
