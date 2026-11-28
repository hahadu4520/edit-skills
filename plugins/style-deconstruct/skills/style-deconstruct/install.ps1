# 一键安装依赖（Windows）：powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
$D = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "正在通过 winget 安装 ffmpeg..."
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
}
$Venv = Join-Path $D "venv"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    python -m venv $Venv
}
$Pip = Join-Path $Venv "Scripts\pip.exe"
& $Pip install --upgrade pip
& $Pip install numpy Pillow faster-whisper
Write-Host "✅ style-deconstruct 依赖安装完成！"
