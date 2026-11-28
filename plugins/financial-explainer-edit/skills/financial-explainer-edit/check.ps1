$ErrorActionPreference = "Stop"
$D = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Write-Host "MISSING: ffmpeg"; exit 1 }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Write-Host "MISSING: node"; exit 1 }
& python (Join-Path $D "scripts\plan\plan.py") --help *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "MISSING: python venv (numpy/Pillow)"; exit 1 }
Write-Host "OK"
