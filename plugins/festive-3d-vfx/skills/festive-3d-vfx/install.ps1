$ErrorActionPreference = "Stop"
$D = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
}
$Venv = Join-Path $D "venv"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) { python -m venv $Venv }
$Pip = Join-Path $Venv "Scripts\pip.exe"
& $Pip install -q --upgrade pip opencv-python-headless Pillow numpy scipy onnxruntime
$ModelDir = Join-Path $D "models"
New-Item -ItemType Directory -Force -Path $ModelDir | Out-Null
$ModelPath = Join-Path $ModelDir "rvm_mobilenetv3_fp32.onnx"
if (-not (Test-Path $ModelPath)) {
    $Url = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"
    Write-Host "Downloading rvm_mobilenetv3_fp32.onnx..."
    Invoke-WebRequest -Uri $Url -OutFile $ModelPath
}
Write-Host "OK: festive-3d-vfx dependencies installed."
