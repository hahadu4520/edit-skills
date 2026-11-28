#!/bin/bash
set -e
D="$(cd "$(dirname "$0")" && pwd)"
if ! command -v ffmpeg >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install ffmpeg; else echo "请先安装 ffmpeg"; exit 1; fi
fi
[ -x "$D/venv/bin/python" ] || python3 -m venv "$D/venv"
"$D/venv/bin/pip" install -U pip numpy Pillow faster-whisper
echo "✅ style-deconstruct 依赖安装完成！"
