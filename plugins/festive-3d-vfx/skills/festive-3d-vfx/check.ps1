$ErrorActionPreference = "Stop"
$D = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Write-Host "MISSING: ffmpeg"; exit 1 }
$Py = Join-Path $D "venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }
& $Py -c "import cv2, numpy, PIL, scipy, onnxruntime" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "MISSING: python packages (opencv-python pillow numpy scipy onnxruntime)"; exit 1 }
$M1 = Join-Path $D "models\rvm_mobilenetv3_fp32.onnx"
$M2 = Join-Path $env:USERPROFILE ".edit-skills\models\rvm_mobilenetv3_fp32.onnx"
$M3 = "D:\视频\12.06-短剧\work_motion_koubo\assets\rvm_mobilenetv3_fp32.onnx"
if (-not ((Test-Path $M1) -or (Test-Path $M2) -or (Test-Path $M3) -or ($env:RVM_ONNX_PATH -and (Test-Path $env:RVM_ONNX_PATH)))) {
    Write-Host "MISSING: rvm_mobilenetv3_fp32.onnx"
    exit 1
}
Write-Host "OK"
