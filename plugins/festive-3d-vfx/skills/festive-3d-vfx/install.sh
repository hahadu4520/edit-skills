#!/usr/bin/env bash
set -e
D="$(cd "$(dirname "$0")" && pwd)"
VENV="$D/venv"
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip opencv-python-headless Pillow numpy scipy onnxruntime
mkdir -p "$D/models"
MODEL="$D/models/rvm_mobilenetv3_fp32.onnx"
if [ ! -f "$MODEL" ]; then
  curl -fsSL -o "$MODEL" "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"
fi
echo "OK: festive-3d-vfx dependencies installed."
