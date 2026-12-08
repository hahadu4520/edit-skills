$ErrorActionPreference = "Stop"
$D = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
}
$Venv = Join-Path $D "venv"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) { python -m venv $Venv }
$Pip = Join-Path $Venv "Scripts\pip.exe"
& $Pip install -q --upgrade pip numpy Pillow faster-whisper edge-tts
Write-Host "✅ financial-explainer-edit 依赖安装完成"
