#!/bin/bash
D="$(cd "$(dirname "$0")" && pwd)"
MISS=()
for c in ffmpeg ffprobe; do command -v "$c" >/dev/null 2>&1 || MISS+=("$c"); done
PY=""
for cand in "$D/venv/bin/python" "$HOME/.codex/skills/pixel-edit/venv/bin/python" "$HOME/.codex/skills/koubo-edit/venv/bin/python" "$HOME/.claude/skills/pixel-edit/venv/bin/python" "$HOME/.claude/skills/koubo-edit/venv/bin/python"; do
  [ -x "$cand" ] && { PY="$cand"; break; }
done
if [ -n "$PY" ]; then
  for m in numpy PIL; do "$PY" -c "import $m" 2>/dev/null || MISS+=("python:$m"); done
  "$PY" -c "import sherpa_onnx" 2>/dev/null || "$PY" -c "import faster_whisper" 2>/dev/null || MISS+=("asr(faster-whisper)")
else
  MISS+=("venv")
fi
if [ ${#MISS[@]} -eq 0 ]; then
  [ "$1" != "--hook" ] && echo "OK：style-deconstruct 拆解依赖已就绪 ($PY)"
  exit 0
fi
echo "style-deconstruct 缺少依赖：${MISS[*]}。请先由 Agent 运行 bash \"$D/install.sh\" 自动安装。"
exit 1
