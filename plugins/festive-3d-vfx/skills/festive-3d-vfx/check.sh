#!/usr/bin/env bash
D="$(cd "$(dirname "$0")" && pwd)"
command -v ffmpeg >/dev/null 2>&1 || { echo "MISSING: ffmpeg"; exit 1; }
PY="$D/venv/bin/python"
[ -x "$PY" ] || PY="python3"
"$PY" -c "import cv2, numpy, PIL, scipy, onnxruntime" >/dev/null 2>&1 || { echo "MISSING: python packages (opencv-python pillow numpy scipy onnxruntime)"; exit 1; }
if [ ! -f "$D/models/rvm_mobilenetv3_fp32.onnx" ] && [ ! -f "$HOME/.edit-skills/models/rvm_mobilenetv3_fp32.onnx" ] && [ -z "${RVM_ONNX_PATH:-}" ]; then
  echo "MISSING: rvm_mobilenetv3_fp32.onnx"
  exit 1
fi
echo "OK"
