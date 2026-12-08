#!/usr/bin/env bash
set -e
D="$(cd "$(dirname "$0")" && pwd)"
command -v ffmpeg >/dev/null 2>&1 || { echo "请先安装 ffmpeg (brew install ffmpeg)"; exit 1; }
[ -x "$D/venv/bin/python" ] || python3 -m venv "$D/venv"
"$D/venv/bin/pip" install -q --upgrade pip numpy Pillow faster-whisper edge-tts
echo "✅ financial-explainer-edit 依赖安装完成"
